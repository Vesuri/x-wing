#include <proto/exec.h>
#include <proto/dos.h>
#include <exec/memory.h>
#include <dos/dos.h>
#include <hardware/dmabits.h>
extern "C" {
#include "runtime.h"
#include "fm_paula.h"
#include "paula_out.h"
#include "fx_play.h"
#include "sb_play.h"
#include "sb_cache.h"
#include "amiga_platform.h"
extern volatile ULONG amiga_ticks;   // amiga_platform.c: CIA ticks
}
#include "Audio.h"
#include "AmigaHardware.h"

// AdLib FM on Paula and the prerendered effects, copied from Secret Weapons of
// the Luftwaffe's Audio.cpp (commit pinned in manifest/references.tsv)
// without its TFH samples. AmigaXDev's shared audio (src/audio/, vendored) renders the
// FM (fm_paula.c) and plays it on Paula (paula_out.c); voice v plays on Paula channel v:
// 0 and 3 left, 1 and 2 right. An effect takes the voice fx_play gives it, a Sound
// Blaster block (XWING_SB, the ADLIB_W.IMS build) voice SB_VOICE (sb_play.c): both are
// lent voices, played at the next vertical blank.
#define POOL_BYTES (FM_POOL_BYTES)
#define SILENCE_BYTES PO_SILENCE_BYTES
#define AUDIO_DMA (DMAF_AUD0 | DMAF_AUD1 | DMAF_AUD2 | DMAF_AUD3)
// Note timing (paula_out.c): every command plays PO_DELAY fields after the field task that
// made it, a key-on's restart at its tick's time plus PO_DELAY + 1.5 fields, so notes keep
// the music driver's grid (291.3 Hz, divisor 1000h) instead of the fields' (up to 20 ms of
// onset jitter: a 28-tick beat on 4 or 5 fields, MEASURED on the intro's Sound Blaster
// reference). The field task runs at the next poll point after the vertical blank (runtime
// video.c), which long main-thread work delays.
#ifndef PO_DELAY
#define PO_DELAY 0
#endif
#define PO_STEPS 0                  // no re-hoster steps: the owner found the smoother attacks not worth
                                    // their cost (about twice the loop renders; AmigaXDev PORT.md)
#define PAULA ((volatile struct po_channel*)aud0ptrPointer)

static int8_t* effectChip[RT_SFX_IDS];
static uint32_t effectBytes[RT_SFX_IDS];
static uint8_t effectVolume[RT_SFX_IDS];
static uint16_t effectTicks[RT_SFX_IDS];
static uint32_t effectKey = 0;
static volatile bool effects = false;
static int8_t* pool = 0;
static const int8_t* silence = 0;
// Speech: two Chip blocks from the start, the next converted while the last may
// still be latched on Paula; at the first block after the effects' stage (the
// driver's 1-byte DSP probe comes before it) they give way to the Chip cache of
// converted blocks (sb_cache.c), which takes the largest free Chip but
// SB_CHIP_RESERVE (owner decision 2026-12-09: the Chip the rest of the game leaves,
// the prerendered effects in it), if that is at least SB_CACHE_MIN_BYTES
static int8_t* sbChip = 0;
static uint32_t sbChipBytes = 0;
static bool sbCached = false, sbSized = false, effectsSettled = false;
static uint8_t sbNext = 0;
#define SB_CHIP_RESERVE (128u * 1024u)  // the system's Chip (requesters, the hand-back)
#define SB_CHIP_BYTES (2 * SB_BLOCK_BYTES)
static bool running = false;

extern "C" {
volatile uint32_t amiga_audio_effect_fields = 0;  // fields the prerender took (diagnostics)
volatile uint32_t amiga_audio_effect_bytes = 0;   // its Chip bytes (diagnostics)
volatile uint8_t amiga_audio_effect_cached = 0;   // 1 loaded from the cache, 2 written to it, 3 digital effects on (diagnostics)
volatile uint32_t amiga_sb_cache_bytes = 0;     // the speech cache's arena, 0 the two blocks (diagnostics)
}

static_assert(sizeof(struct rt_sfx_write) == sizeof(struct fm_write), "capture and fm_effect write layouts");
static_assert(RT_SFX_IDS == FX_IDS && RT_SFX_PLAYERS == FX_PLAYERS, "runtime and fx_play sizes");

bool Audio::begin()
{
    pool = (int8_t*)AllocMem(POOL_BYTES + SILENCE_BYTES, MEMF_CHIP | MEMF_CLEAR);
    if (!pool) return false;
    silence = pool + POOL_BYTES;
    po_init(PAULA, silence, PO_DELAY, PO_STEPS);
    fm_init(pool, POOL_BYTES);
#ifdef XWING_SB
    sbChipBytes = SB_CHIP_BYTES;
    sbChip = (int8_t*)AllocMem(sbChipBytes, MEMF_CHIP | MEMF_CLEAR);
    sbCached = sbSized = effectsSettled = false;
    if (!sbChip) return false;
#endif
    return true;
}

// A one-shot effect the capture holds is prerendered; the loops (no end in the
// capture) stay on the FM re-hoster.
static bool wanted(uint8_t id)
{
    return rt_sfx_writes[id] && rt_sfx_ticks[id];
}

// The effect cache: the rendered samples in the game drawer, keyed by what they
// come from: fm_effect's version, PAL/NTSC, the cache's format, the music
// driver's file and SFXADL.LFD's effects (the capture runs the driver as its
// init leaves it, docs/translator-design.md Sound: effects). Big-endian:
// "XWF2", version, key, count; count entries (id, volume, its capture's end
// tick, bytes); the samples in that order.
#define CACHE_NAME "sfx.cache"
#define CACHE_MAGIC 0x58574632u     // "XWF2"
#define EFFECTS_NAME "RESOURCE/SFXADL.LFD"
#define OPTIONS_NAME "OPTIONS.CFG"
#define OPTIONS_DIGITAL 12          // OPTIONS.CFG's byte: digital sound effects (FASTNO.CFG 0, FASTYES.CFG 1; DS:BE3Ah)
struct CacheEntry {
    uint8_t id, volume;
    uint16_t ticks;
    uint32_t bytes;
};
// The capture's effects (plat_sfx_effects) until it ends: SFXADL.LFD's ADLB
// payloads back to back, and their key
static uint8_t* payload = 0;
static uint32_t payloadAlloc = 0, sourceKey = 0;

static uint32_t fnv(uint32_t h, const void* data, uint32_t n)
{
    const uint8_t* p = (const uint8_t*)data;
    while (n--) h = (h ^ *p++) * 16777619u;
    return h;
}

// Stops every play first: the field task may be reading the samples.
static void freeEffects()
{
    Disable();
    effects = false;
    fx_clear();
    Enable();
    for (uint8_t id = 0; id < RT_SFX_IDS; ++id) {
        if (effectChip[id]) FreeMem(effectChip[id], effectBytes[id]);
        effectChip[id] = 0;
    }
    effectKey = 0;
    amiga_audio_effect_bytes = 0;
}

static void freePayload()
{
    amiga_io_begin();
    if (payload) FreeMem(payload, payloadAlloc);
    amiga_io_end();
    payload = 0;
    payloadAlloc = 0;
}

static void registerEffects(uint32_t key)
{
    for (uint8_t id = 0; id < RT_SFX_IDS; ++id) {
        if (!effectChip[id]) continue;
        amiga_audio_effect_bytes += effectBytes[id];
        fx_effect(id, effectChip[id], effectBytes[id], effectVolume[id], effectTicks[id] * 512u / 9u, silence);
    }
    effectKey = key;
    effects = true;
}

// A whole file into Fast RAM (MEMF_ANY), inside an I/O window; 0 if it cannot be
// read. *bytes its length, *alloc what to free.
static uint8_t* readFile(const char* name, uint32_t* bytes, uint32_t* alloc)
{
    uint8_t* data = 0;
    BPTR f = Open((CONST_STRPTR)name, MODE_OLDFILE);
    if (!f) return 0;
    LONG n = -1;
    if (Seek(f, 0, OFFSET_END) >= 0) n = Seek(f, 0, OFFSET_BEGINNING);
    if (n > 0 && (data = (uint8_t*)amiga_alloc_fast((ULONG)n, 0)) != 0 && Read(f, data, n) != n) {
        FreeMem(data, (ULONG)n);
        data = 0;
    }
    Close(f);
    *bytes = *alloc = data ? (uint32_t)n : 0;
    return data;
}

// Digital sound effects on in OPTIONS.CFG, the file the game reads its options
// from (FRONTEND.OVL+02BD2: 26 bytes at DS:BE2Eh, the byte at offset 12 digital effects); off
// when it cannot be read (the game's default, FRONTEND.OVL+02C1D)
static bool digitalEffects()
{
    uint8_t options[26];
    bool on = false;
    amiga_io_begin();
    BPTR f = Open((CONST_STRPTR)OPTIONS_NAME, MODE_OLDFILE);
    if (f) {
        on = Read(f, options, sizeof options) > OPTIONS_DIGITAL && options[OPTIONS_DIGITAL];
        Close(f);
    }
    amiga_io_end();
    return on;
}

// The capture's sources: SFXADL.LFD's ADLB payloads into payload (in file
// order; its RMAP skipped, any other entry refused), their sizes and count, and
// the cache key over them, the driver's file and the render's version.
static bool readSources(uint32_t* key, uint32_t* bytes, uint8_t* count, uint16_t* size)
{
    uint32_t lfdBytes, lfdAlloc, drvBytes, drvAlloc;
    bool ok = false;
    amiga_io_begin();
    uint8_t* lfd = readFile(EFFECTS_NAME, &lfdBytes, &lfdAlloc);
    uint8_t* drv = readFile(driver_name, &drvBytes, &drvAlloc);
    if (lfd && drv && (payload = (uint8_t*)amiga_alloc_fast(lfdBytes, 0)) != 0) {
        payloadAlloc = lfdBytes;
        uint32_t at = 0, out = 0;
        uint8_t n = 0;
        ok = true;
        while (ok && at < lfdBytes) {
            const uint8_t* h = lfd + at;
            uint32_t len = at + 16 > lfdBytes ? 0 : h[12] | h[13] << 8 | h[14] << 16 | (uint32_t)h[15] << 24;
            ok = at + 16 <= lfdBytes && len <= lfdBytes - at - 16;
            if (!ok) break;
            if (h[0] == 'A' && h[1] == 'D' && h[2] == 'L' && h[3] == 'B') {
                ok = n < RT_SFX_IDS - 4 && len && len < 0x10000u;
                if (ok) {
                    CopyMem((APTR)(h + 16), payload + out, len);
                    size[n++] = (uint16_t)len;
                    out += len;
                }
            } else {
                ok = h[0] == 'R' && h[1] == 'M' && h[2] == 'A' && h[3] == 'P';
            }
            at += 16 + len;
        }
        ok = ok && n;
        if (ok) {
            uint32_t h = 2166136261u, v[3] = {FM_EFFECT_VERSION, CACHE_MAGIC, fm_ntsc};
            h = fnv(h, v, sizeof v);
            h = fnv(h, drv, drvBytes);
            h = fnv(h, size, n * sizeof size[0]);
            h = fnv(h, payload, out);
            *key = h | 1;   // 0: none loaded
            *bytes = out;
            *count = n;
        }
    }
    if (lfd) FreeMem(lfd, lfdAlloc);
    if (drv) FreeMem(drv, drvAlloc);
    amiga_io_end();
    if (!ok) freePayload();
    return ok;
}

// The cache's samples straight into Chip, in one I/O window; false (nothing
// kept) unless every entry comes back whole under this key.
static bool loadCache(uint32_t key)
{
    uint32_t head[4];
    struct CacheEntry entry[RT_SFX_IDS];
    bool ok = false;
    amiga_io_begin();
    BPTR f = Open((CONST_STRPTR)CACHE_NAME, MODE_OLDFILE);
    if (f) {
        ok = Read(f, head, sizeof head) == sizeof head && head[0] == CACHE_MAGIC &&
             head[1] == FM_EFFECT_VERSION && head[2] == key && head[3] && head[3] <= RT_SFX_IDS &&
             Read(f, entry, head[3] * sizeof entry[0]) == (LONG)(head[3] * sizeof entry[0]);
        for (uint32_t k = 0; ok && k < head[3]; ++k) {
            const struct CacheEntry& e = entry[k];
            ok = e.id < RT_SFX_IDS && !effectChip[e.id] && e.ticks && e.bytes >= 2 &&
                 e.bytes <= FX_EFFECT_BYTES && !(e.bytes & 1) &&
                 (effectChip[e.id] = (int8_t*)AllocMem(e.bytes, MEMF_CHIP)) != 0;
            if (!ok) break;
            effectBytes[e.id] = e.bytes;
            effectVolume[e.id] = e.volume;
            effectTicks[e.id] = e.ticks;
            ok = Read(f, effectChip[e.id], e.bytes) == (LONG)e.bytes;
        }
        Close(f);
    }
    amiga_io_end();
    if (!ok) freeEffects();
    return ok;
}

// The rendered samples to the cache in one I/O window and one Write, the file
// made as the game's are: MODE_NEWFILE, Close, MODE_OLDFILE. Without memory
// for the file's image nothing is written; a failed write leaves a file the
// next load refuses.
static void saveCache(uint32_t key)
{
    uint32_t head[4] = {CACHE_MAGIC, FM_EFFECT_VERSION, key, 0}, total = sizeof head;
    struct CacheEntry entry[RT_SFX_IDS];
    for (uint8_t id = 0; id < RT_SFX_IDS; ++id) {
        if (!effectChip[id]) continue;
        struct CacheEntry& e = entry[head[3]++];
        e.id = id;
        e.volume = effectVolume[id];
        e.ticks = effectTicks[id];
        e.bytes = effectBytes[id];
        total += sizeof e + e.bytes;
    }
    amiga_io_begin();
    uint8_t* image = (uint8_t*)amiga_alloc_fast(total, 0);
    amiga_io_end();
    if (!image) return;
    uint8_t* p = image;
    CopyMem(head, p, sizeof head);
    p += sizeof head;
    CopyMem(entry, p, head[3] * sizeof entry[0]);
    p += head[3] * sizeof entry[0];
    for (uint32_t k = 0; k < head[3]; ++k) {
        CopyMem(effectChip[entry[k].id], p, entry[k].bytes);
        p += entry[k].bytes;
    }
    amiga_io_begin();
    BPTR f = Open((CONST_STRPTR)CACHE_NAME, MODE_NEWFILE);
    if (f) {
        Close(f);
        f = Open((CONST_STRPTR)CACHE_NAME, MODE_OLDFILE);
    }
    if (f) {
        if (Write(f, image, total) == (LONG)total) amiga_audio_effect_cached = 2;
        Close(f);
    }
    FreeMem(image, total);
    amiga_io_end();
}

// At the music driver's init (plat_sfx_effects, game time paused): none with
// digital effects on in OPTIONS.CFG (the game plays its digital effects; FM
// effects it still starts stay on the re-hoster); the samples from the cache
// when it holds this installation's; else the effects for the runtime's
// capture, which renderEffects then renders and caches.
const uint8_t* Audio::effectSources(uint32_t* bytes, uint8_t* count, uint16_t* size)
{
    if (!pool || effects || payload) return 0;
    uint32_t start = amiga_frames, key;
    effectsSettled = true;          // unless a capture is wanted (renderEffects settles it)
    if (digitalEffects()) {
        amiga_audio_effect_cached = 3;
        return 0;
    }
    if (!readSources(&key, bytes, count, size)) return 0;
    if (loadCache(key)) {
        freePayload();
        amiga_audio_effect_cached = 1;
        registerEffects(key);
        amiga_audio_effect_fields = amiga_frames - start;
        return 0;
    }
    sourceKey = key;
    effectsSettled = false;
    return payload;
}

// Prerendered effects, from the runtime's capture (plat_sfx_captured, game time
// paused): each wanted id through fm_effect in Fast, then its own Chip block,
// and the cache written. Every wanted id or none: all render or none is kept
// (those effects then stay on FM).
void Audio::renderEffects(bool captured)
{
    uint32_t start = amiga_frames;
    effectsSettled = true;          // the effects' Chip taken below, before any speech
    freePayload();
    if (!pool || !captured) return;
    freeEffects();
    amiga_io_begin();
    int16_t* render = (int16_t*)amiga_alloc_fast(FX_EFFECT_BYTES * 2, 0);
    amiga_io_end();
    if (!render) return;
    bool ok = true;
    for (uint8_t id = 0; ok && id < RT_SFX_IDS; ++id) {
        if (!wanted(id)) continue;
        uint32_t level = 0;
        uint32_t n = fm_effect(rt_sfx_opl, (const struct fm_write*)&rt_sfx_capture[rt_sfx_first[id]],
                               rt_sfx_writes[id], render, FX_EFFECT_BYTES, &level);
        int8_t* pcm = (int8_t*)render;
        uint32_t bytes = n < 2 ? 2 : (n + 1) & ~1u;
        for (uint32_t k = n; k < bytes; ++k) pcm[k] = 0;
        amiga_io_begin();
        int8_t* chip = (int8_t*)AllocMem(bytes, MEMF_CHIP);
        amiga_io_end();
        if (!chip) {
            ok = false;
            break;
        }
        CopyMem(pcm, chip, bytes);
        effectChip[id] = chip;
        effectBytes[id] = bytes;
        effectVolume[id] = fx_effect_volume(level);
        effectTicks[id] = rt_sfx_ticks[id];
    }
    amiga_io_begin();
    FreeMem(render, FX_EFFECT_BYTES * 2);
    amiga_io_end();
    if (!ok) {
        freeEffects();
        return;
    }
    registerEffects(sourceKey);
    saveCache(sourceKey);
    amiga_audio_effect_fields = amiga_frames - start;
}

extern "C" int amiga_audio_effect_wanted(uint8_t)
{
    return pool != 0;
}

extern "C" const uint8_t* amiga_audio_effect_sources(uint32_t* bytes, uint8_t* count, uint16_t* size)
{
    return Audio::effectSources(bytes, count, size);
}

extern "C" void amiga_audio_effects(int captured)
{
    Audio::renderEffects(captured != 0);
}

void Audio::end()
{
    freeEffects();
    sb_clear();
    sb_cache_init(0, 0);
    sbCached = sbSized = false;
    if (sbChip) FreeMem(sbChip, sbChipBytes);
    sbChip = 0;
    if (pool) FreeMem(pool, POOL_BYTES + SILENCE_BYTES);
    pool = 0;
}

void Audio::takeOver()
{
    if (!pool) return;
    Disable();
    po_start();
    Enable();
    AmigaHardware::setDMAChannels(AUDIO_DMA, true);
    running = true;
}

void Audio::handBack()
{
    running = false;
    Disable();
    po_stop();
    Enable();
    AmigaHardware::setDMAChannels(AUDIO_DMA, false);
}

// paula_out.c's: a DMACON write and a busy wait of raster lines.
extern "C" void plat_paula_dma(uint16_t bits)
{
    *dmaconPointer = bits;
}

extern "C" void plat_paula_wait(uint16_t lines)
{
    uint16_t line = *vhposrPointer >> 8;
    while (lines) {
        uint16_t now = *vhposrPointer >> 8;
        if (now != line) {
            line = now;
            --lines;
        }
    }
}

static inline uint16_t beamLine()
{
    // VPOSR and VHPOSR as one longword: V8 and the line from one moment (AmigaXDev's PORT.md)
    return (uint16_t)((*(volatile uint32_t *)vposrPointer >> 8) & 511u);
}

void Audio::service()
{
    if (!running) return;
    // The OPL state between two ticks' writes (Secret Weapons of the Luftwaffe's docs/irq-plan.md I5): the
    // field task runs at interrupt level, the tick masked for the copy. The music never sets
    // rhythm mode (MEASURED: no BDh write with bit 5 in the sound references), so the drums'
    // key-on counts stay 0 and their source's stamp untimed.
    typedef uint32_t __attribute__((may_alias)) Long;
    static uint8_t opl[256] __attribute__((aligned(4)));
    static uint8_t keyon[FM_KEYS], starts[RT_SFX_IDS] __attribute__((aligned(4)));
    static uint32_t keyonAt[FM_SOURCES];
    static struct fx_driver driver;
    Disable();
    for (uint16_t k = 0; k < 256; k += 4) *(Long*)(opl + k) = *(const Long*)(rt_opl + k);
    for (uint16_t k = 0; k < 9; ++k) keyon[k] = rt_opl_keyon[k];
    for (uint16_t k = 0; k < 9; ++k) keyonAt[k] = rt_opl_keyon_at[k];
    for (uint16_t k = 0; k < RT_SFX_IDS; k += 4) *(Long*)(starts + k) = *(const Long*)(rt_sfx_starts + k);
    bool play = effects && rt_sfx_read(driver.active, driver.id, driver.volume, driver.owner);
    uint8_t speaker = rt_sb_speaker;
    Enable();
    keyonAt[FM_DRUMS] = 0xffffffffu;
#ifdef XWING_PLANT_FIELD_ONSETS     // the note timing's plant (make t-sab-amiga-onsets): every restart untimed, at the field
    for (uint16_t k = 0; k < FM_SOURCES; ++k) keyonAt[k] = 0xffffffffu;
#endif
    // The effects and the speech block first: they take their OPL channels
    // and Paula voices (the effects voices 0-2, the block SB_VOICE).
    struct fm_voice v[FM_VOICES], t[FM_VOICES];
    uint16_t mask = play ? fx_field(&driver, starts, t) : 0;
    uint8_t ended = 0;
    uint16_t sb = 0;
    if (sbChip) {
        Disable();
        sb = sb_field(speaker, t, &ended);
        Enable();
        (void)ended;    // IRQ 7 comes from the DSP's own time (amiga_platform.c)
    }
    fm_field(opl, keyon, mask | sb, v);
    uint8_t lent = 0;
    for (uint16_t k = 0; k < FM_VOICES; ++k) {
        if ((mask | sb) & FM_RESERVE(k)) {
            v[k] = t[k];
            lent |= (uint8_t)(1u << k);
        }
    }
    Disable();
    po_field(v, lent, keyon, keyonAt);
    Enable();
}

// Each CIA tick's entry, before the game's IRQ0 runs (amiga_platform.c cia_tick, level 6).
void Audio::tick()
{
    po_tick(rt_irq0_runs, beamLine());
}

// The vertical blank (level 3; in I/O windows Exec's VERTB chain): the tick masked.
void Audio::verticalBlank()
{
    if (!running) return;
    Disable();
    po_vblank();
    Enable();
}

extern "C" void amiga_audio_service(void)
{
    Audio::service();
}

extern "C" void amiga_audio_tick(void)
{
    Audio::tick();
}

// The cache in place of the two blocks, once, at the first block: nothing plays yet.
static void sizeCache()
{
    sbSized = true;
    amiga_io_begin();
    uint32_t largest = AvailMem(MEMF_CHIP | MEMF_LARGEST);
    uint32_t bytes = largest > SB_CHIP_RESERVE ? (largest - SB_CHIP_RESERVE) & ~(SB_CACHE_PAGE - 1) : 0;
    if (bytes > SB_CACHE_PAGES_MAX * SB_CACHE_PAGE) bytes = SB_CACHE_PAGES_MAX * SB_CACHE_PAGE;
    int8_t* arena = bytes >= SB_CACHE_MIN_BYTES ? (int8_t*)AllocMem(bytes, MEMF_CHIP | MEMF_CLEAR) : 0;
    if (arena && sb_cache_init(arena, bytes)) {
        FreeMem(sbChip, sbChipBytes);
        sbChip = arena;
        sbChipBytes = bytes;
        sbCached = true;
        amiga_sb_cache_bytes = bytes;
    } else if (arena) {
        FreeMem(arena, bytes);
    }
    amiga_io_end();
}

// DSP 14h (ports.c, plat_sb_block): the block's guest bytes (unsigned, guest
// RAM byte-reversed as runtime.h rd8 reads it) converted to signed in Chip, padded
// with a zero to an even length (sb_cache.c: once while its bytes stay, else in the
// next of the two blocks), played from the next field.
extern "C" void amiga_audio_sb_block(uint32_t linear, uint32_t length, uint32_t rate)
{
    if (!sbChip || length > SB_BLOCK_BYTES || linear + length > RT_GUEST_BYTES) {
        rt_stop("Sound Blaster block outside the speech buffer (linear, length)", linear, length);
    }
    // In flight the game plays blocks from the EMS page frame (the Sound Blaster
    // m14 reference: E9741h, 1C09h): its pages are copied in first (runtime.h rt_frame).
    rt_frame(linear, length);
    if (!sbSized && effectsSettled) {
        sizeCache();
    }
    const uint8_t* src = rt_guest - linear;
    const int8_t* chip;
    if (sbCached) {
        chip = sb_cache_block(src, linear, length);
    } else {
        uint32_t check[2];
        int8_t* next = sbChip + sbNext * SB_BLOCK_BYTES;
        sb_convert(next, src, length, check);
        sbNext ^= 1;
        chip = next;
    }
    Disable();
    sb_block(chip, length, rate, silence);
    Enable();
}

// DSP D0h (1) and D4h (0).
extern "C" void amiga_audio_sb_pause(uint32_t paused)
{
    Disable();
    sb_pause(paused);
    Enable();
}
