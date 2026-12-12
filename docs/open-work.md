# Open work

Steps of the [port plan](port-plan.md), in order. P0 to P7 and P10 are done: the
reference loop (`make dos-reference`, 21 pinned milestones, the combat film m17 among
them), the static and live map, x86 semantics (`make test-x86`), the 68020 backend
(`make test-m68k`), the first vertical slice (`make test-amiga`), the whole game (host
lockstep and the Amiga replay over every pinned milestone, gate 6; flight milestones
resume from a save at the flight's start, `make t-resume-<milestone>`), the music and
prerendered effects on Paula (`make gates-audio`, `make test-amiga-audio`,
`make t-amiga-sfx`) and the Sound Blaster build, the default, with the intro's speech on
Paula (`make test-amiga-speech`; [translator design](translator-design.md), Speech).
Releases are packaged on reduced gates (`make release`, [release](release.md)); the
latest is 0.8, a beta (`docs/design.md`, "Release 0.7").

1. P8, speed ([port plan](port-plan.md#p8-speed-gate-7)). The instruments, the steps
   taken and their figures are in [perf-method](perf-method.md). The combat film, m17,
   is the combat window (owner decision 2026-11-19); its frames fixture is at a median of
   about 180 ms per frame on the 68030 model (MEASURED, [perf-method](perf-method.md#steps)).
   P8 ends with step 15 done and the film measured as it then stands (owner decision
   2026-12-01, `docs/design.md`). The intro has no target yet (the owner's to set).
   Smaller translator items, priced under 4% of m17, are dropped (owner decision
   2026-12-04); further gains need natives with other algorithms, as a native that
   transcribes the original saves at most about a fifth of its routine.
   1. Step 3, instruments: re-profile the film for the costs only the Amiga has, the C2P,
      the present and the FM render, against the reference's own frame interval, the
      ceiling (the intro 103 ms, the film's window 23.1 ms;
      [perf-method](perf-method.md#instruments)). Also open: whether the film's playback
      costs what the same flight would live (m13's window shows another scene).
   2. Step 15, the 68040 check and gate 7: the release works on the owner's real A1200
      with a 68040 at 40 MHz and 32 MB of Zorro III Fast RAM, flight included (0.4 and
      the 0.7 test archive, owner 2026-12-01 and 2026-12-09). On FS-UAE's 68040 (not
      cycle exact, the image of `0bbb84e`): the combat film median 160 ms, the Enter Sim
      window 60 ms (MEASURED, one run each). Left: gate 7's checklist.
   3. Step 18, the flight's top costs in the owner's play (PC samples of three 15 s
      windows: a nebula, a large vector ship, a hyperspace jump; FS-UAE's 68030 at full
      speed, so below about 2% is noise; the image `7a2f625`). By pooled share:
      1. FLIGHT's scanline walk, 21.5% (`span_walk`); not iterated further (owner
         decision 2026-12-09).
      2. The scaled sprite draw, 12.9% (up to 26% in the nebula): the cell walk's fills
         +24A4F, +235FE and the `sprite_row` native.
      3. The C2P, 7.9%.
      4. The music driver, 7.2%, spread over its routines.
      5. Loading in hyperspace, 6.1% (16.6% of its window); the byte loop is native
         since (`getc_loop`), its gain unmeasured, as the meter's windows hold no load.
      6. Generated polygon and object routines, about 6%, none above 1.2%: +1C288,
         +26A20, +1D846, +1A1FE, +03710, +1F751.
      7. Natives already: the starfield 3.6%, the coverage scan 3.1%, the edge
         projection 2.8%, the proximity test 2.3%, the object scan 1.2%.
      Entering the flight holds 92 fields in FRONTEND's hangar exit and 94 in FLIGHT's
      resource reader +18856 before the first flight frame (MEASURED, the 68030 model);
      P8's end does not wait for it (owner decision 2026-12-09).
   4. The owner's nebula film (`ref/films/NEBULAE.CLP`): the costs of its two windows,
      `tools/perf_film.py --scene nebulae` (three nebulae in view, 182 ms per frame)
      and `--scene explosion` (zoomed in on an explosion, the film playing after P, about
      200 ms per frame), 100 fields each on the 68030 model, the image of `bbe1945`
      (MEASURED, one run each; inclusive shares from `tools/profile_tree.py`). The
      scanline walk, 17.9% and 19.6%, stays as it is (owner decision 2026-12-09).
      1. The `sprite_row` native's own costs in the nebulae window, with the clipped
         loop native (perf-method step 31; the image of that commit, 167 ms a frame):
         the packet decode `sr_packet` 3.4% and `sr_head` 1.5%, the direct path's checks
         `sr_direct` 2.3%, the clipped loop's `cl_draw` 1.6% and `cl_loop` 1.0%, the cell
         stores (`sr_cells`, `sr_cell0`, `sr_cell`, `cl_cells`) about 4.4%; the draw in all
         19.5% of the window. Since then the decode by tables (step 32: `sr_packet` 3.39% →
         2.81% of the capture) and the window once per row segment with the span path in
         one cache-sized block (step 33): the native 16.45% → 15.10% (MEASURED, one run each).
         Left in it: the decode 2.9%, the cells' stores (`sr_cells` and its cells) about 3.6%,
         the clipped loop about 2.5%.
      2. The polygon objects: FLIGHT.OVL+1C288 is 22.0% of the explosion window
         inclusive (433 calls, about 43 a frame; its self 3.4%), under the object draw
         +15D80. Below it: the edges +21DF8 4.7% (the `edge_project` native 3.7%), +202C0
         3.9%, +1E900 3.3%, +21CDA 1.8%, the `vertex_transform` native 1.7%; +20873 and
         +1F751 under both +202C0 and +1E900. In the nebulae window +1C288's self is 2.4%.
         +1C288 is a dispatcher on the primitive's type byte (FF, 40/41, 80/81, 82/83, 1-7)
         into about 5 KB of handlers (+1C3DD to +1D6AC); its own 3.2% is spread thin, the
         hottest instruction 0.1% (MEASURED, the explosion window at `c4ef877`, 403 calls).
         The most self-contained hot piece under it is the edge emitter: +20873 and its
         steppers +1F751, +1F7EF and +1FC72, which append each edge's per-line records to the
         span lists (`[2DBA]`, the line heads at `D016h`) the scanline walk reads; 2.5% of the
         window, about 3.8% with +20768 and +1EEF4. Not started (owner, 2026-12-12: the
         sprite decode first).
      3. The music driver, ADLIB_W.IMS: 10.4% of the explosion window, where the film
         plays with its music after P, against 0.42% of the nebulae window, where no P is
         pressed (7.2% pooled in the owner's play, step 18). Its timer interrupt runs at
         the DOS rate: 589 IRQ0 deliveries in the 100 fields, 294 Hz (PIT divisor 1000h),
         every one running the sequencer +017E0 (582 calls). With the music playing a tick
         averages 1,282 guest instructions (755,080 in all, 13.9 cycle units each), so the
         cost is the original driver's own work, not a higher rate or the port's I/O: the
         OPL writes +04BCB (1,693 calls, a shadow of each register skips repeats) are 0.5%
         and `rt_out8` 0.2% (MEASURED, the image of `7ebfbb9`, `tools/perf_film.py --scene
         explosion`, IRQ0 counts in its gdb log). By self cost:
         1. Finding a track again, 4.0%: each time a player reaches its next event the
            sequencer re-finds its track chunk from the sound's start (+007D8, 406 calls):
            a walk over the chunks, comparing each 4-byte tag byte by byte with a huge
            pointer normalised per byte, reading each chunk's big-endian length a byte at a
            time (+00AA2, 1,038 calls) and shifting it with the C runtime's 32-bit shift,
            one bit per LOOP pass (+04E9A and +04EEA, 3,136 calls each). The most
            self-contained piece: a pure function of the sound table (`[70Ah]`), the header
            size (`[70Eh]`), the sound, the tag and the index, returning a far pointer.
         2. The per-tick player loop +017E0, 0.9%: eight players of 34h bytes, 32-bit
            position arithmetic in register pairs and a DIV per tick.
         3. Reading events, 1.8%: the variable-length delta +01DBE (1,207 calls), the MIDI
            event decode +025DC (572) and the dispatch +02D74 (492).
         4. The rest, about 3.7%, spread over the note, instrument and OPL routines.
2. P9's gate 8 ([port plan](port-plan.md#p9-release-gate-8)), after P8. In place: the
   archive allowlist and original-bytes scan, the version strings, the reproducible
   image, the installer's seven modes, the Workbench start, the WHDLoad CPU matrix
   ([WHDLoad](whdload.md)) and save and exit (`make test-save-exit`;
   [release](release.md)). Still open:
   1. Fast RAM in flight: the low-water marks (789,912 bytes Fast and 134,160 Chip free
      at the lowest, [WHDLoad](whdload.md#memory)) cover the effect prerender, the logo,
      the intro and the attract sequence, not a flight or a start from `sfx.cache`.
   2. The minimum Fast RAM without WHDLoad, for the ReadMe: 8 MiB passes on the 68020,
      68030 and 68060; runs below it need the harness to attach gdb to FS-UAE without a
      preset, which fails today.
   3. Speech in flight on the Amiga: blocks in the EMS page frame play with the frame's
      pages copied in first (`src/audio/sb_play.c`), but no Amiga test plays one, as the Amiga
      replay of the Sound Blaster build stops at the first DSP status read
      (`plat_dsp_status`; MEASURED, `make test-amiga` at m01).
   4. Saving under WHDLoad: `make test-save-exit` runs without WHDLoad, and the README
      says saving is untested there.
   5. The real-hardware pass: the game and the mouse work on the owner's A1200 with a
      68040; the digital and proportional joystick checks are left.
   Acceptance: the P9 gate in the port plan.
3. Optional, low priority: key-on times from the IRQ0 deliveries owed (AmigaXDev 24e7d5e,
   its `PORT.md`, "Audio"). `po_tick` takes `rt_irq0_owed()` (the deliveries run plus the
   ticks posted, not yet taken) instead of `rt_irq0_runs`, so a note behind a held IRQ0 tick
   starts on the tick it was owed to. X-Wing's runtime is Secret Weapons of the Luftwaffe's
   and lacks the function (AmigaXDev's `machine.c`); copy it, then compare `po_stats` late,
   timed and `lines_max` over a music scene with both counts, and switch only if late does
   not rise.
