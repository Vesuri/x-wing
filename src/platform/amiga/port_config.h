/* The audio options of AmigaXDev's shared audio (src/audio/, vendored by
 * amigaxdev.dosaudio; its PORT.md, "Audio (audio/)"). X-Wing's runtime is its own:
 * this file holds only what the audio reads. */
#ifndef XWING_PORT_CONFIG_H
#define XWING_PORT_CONFIG_H

/* The prerendered effects: ADLIB.IMS's PIT divisor 1000h (1193182 / 4096 Hz), 512/9 output
 * samples a tick at FM_EFFECT_RATE, a release tail of 583 ticks (2 s) after the last write. */
#define FM_EFFECT_TICK_NUM 512u
#define FM_EFFECT_TICK_DEN 9u
#define FM_EFFECT_TAIL_TICKS 583u
#define FM_EFFECT_TICK_HZ (1193182.0 / 4096)
#define FM_EFFECT_FIXES 1           /* the render X-Wing had (FM_EFFECT_VERSION 3) */
#define FM_EFFECT_ATTACK_END 0
#define FM_EFFECT_SHORT_FADE 0

#define FM_STATICS_ALIGNED 1
#define FM_LEVEL_SHIFT 6            /* the FM level halved (docs/design.md, FM level) */
#define FM_RESERVE_SLOTS 0          /* the effect player reserves voices by FM_RESERVE(v) */
#define FM_LOOP_INDEX 1             /* P8 step 14 */

#define SB_QUEUE 1

/* The read-ahead for the game's files (amiga_platform.c plat_read): the C library reads
 * 512 bytes at a time (docs/perf-method.md). */
#ifndef FILE_BUFFER_BYTES                 /* tools/file_buffer_sweep.py sets it */
#define FILE_BUFFER_BYTES 8192u
#endif
#define FILE_BUFFER_EOF_STOP 0
#define FILE_BUFFER_RELEASE 0

#endif
