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
    // The prerendered effects of the runtime's capture (fx_play.c), at
    // plat_sfx_captured.
    static void loadEffects();

    // DMA on for the four channels on a silent loop; off again, volume 0.
    static void takeOver();
    static void handBack();

    // The field task after a vertical blank (plat_service; in I/O windows a
    // software interrupt, XWing.cpp): the next commands.
    static void service();
    // Vertical blank (in I/O windows Exec's VERTB chain): the commands on Paula.
    static void verticalBlank();
};

#endif
