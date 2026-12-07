#ifndef _AUDIO_H
#define _AUDIO_H

#include "Util.h"

// AdLib FM on Paula (Secret Weapons of the Luftwaffe's docs/sound-plan.md): the FM re-hoster (fm_paula.c) turns
// the guest's OPL registers into four voice commands in the main program at
// each vertical blank; the vertical blank stages them on Paula. DMA stays on,
// silence is volume 0; a key-on restarts its channel's loop.
class Audio {
public:
    // The Chip loop pool and the re-hoster (before the takeover); false
    // without the Chip RAM.
    static bool begin();
    static void end();
    // The prerendered effects (fx_play.c), at the music driver's init: the
    // effects for the runtime's capture (plat_sfx_effects; 0 for none: the
    // samples from the cache, or digital effects on), then their render and
    // cache at plat_sfx_captured (captured false: the capture was refused).
    static const uint8_t* effectSources(uint32_t* bytes, uint8_t* count, uint16_t* size);
    static void renderEffects(bool captured);

    // DMA on for the four channels on a silent loop; off again, volume 0.
    static void takeOver();
    static void handBack();

    // The field task after a vertical blank (plat_service; in I/O windows a
    // software interrupt, XWing.cpp): the next commands.
    static void service();
    // Vertical blank (in I/O windows Exec's VERTB chain): the commands on Paula.
    static void verticalBlank();
    // Each CIA tick's entry, before the game's IRQ0 (amiga_platform.c cia_tick): the restarts
    // due at this tick start (note timing, rt_opl_keyon_at).
    static void tick();
};

#endif
