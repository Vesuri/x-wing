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
latest is 0.9, a beta (`docs/design.md`, "Release 0.9").

1. P8, speed ([port plan](port-plan.md#p8-speed-gate-7)). The instruments, the steps
   taken and their figures are in [perf-method](perf-method.md). The combat film, m17,
   is the combat window (owner decision 2026-11-19); its frames fixture is at a median of
   about 180 ms per frame on the 68030 model (MEASURED, [perf-method](perf-method.md#steps)).
   P8 ends with step 15 done and the film measured as it then stands (owner decision
   2026-12-01, `docs/design.md`). The intro work in item 1.5 uses DOS timing as its reference.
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
   4. The owner's nebula film (`ref/films/NEBULAE.CLP`). The targets, in order (owner
      decision 2026-12-12, `docs/design.md`, "P8 hand natives"): the music driver's track
      find (3.1 below, parked), the edge emitter (2.3, blocked like it), the clipped loop's decode and
      layout (1.4, perf-method step 34); then (owner decision 2026-12-14) the hyperspace
      streaks (4.1 below, the scanline walk reopened) and the cockpit redraw's hitch (4.2),
      before the edge emitter. The costs of its two windows,
      `tools/perf_film.py --scene nebulae` (three nebulae in view, 182 ms per frame)
      and `--scene explosion` (zoomed in on an explosion, the film playing after P, about
      200 ms per frame), 100 fields each on the 68030 model, the image of `bbe1945`
      (MEASURED, one run each; inclusive shares from `tools/profile_tree.py`). The
      scanline walk, 17.9% and 19.6%, was left as it is (owner decision 2026-12-09) until
      the streaks reopened it (2026-12-14).
      1. The scaled sprite draw in the nebulae window: the `sprite_row` native 15.1%
         after perf-method steps 31 to 33 (the clipped loop native, the decode by tables,
         the window checked once per row segment; 16.45% before 32 and 33), the generated
         fill +235FE 2.0% beside it (MEASURED, the image of `795278e`, one run; per label
         of `compute_sprite_row.s` from its PC samples). Its pieces:
         1. The walk loop's cell stores, 3.3%: `sr_cells` 1.5%, `sr_cell` 0.9% and
            `sr_cell0` 0.9%.
         2. The packet decode `sr_packet`, 2.9%: 12 instructions a packet since step 32.
         3. The span head and its window check, 2.9%: `sr_head` 2.0%, `sr_whole` 0.6%,
            `sr_restored` 0.2%, `sr_segment` 0.1%.
         4. The clipped loop, 4.3% after step 34 (191 cycle units a span test; the
            bound in a register, the span path in one place): `cl_draw` 1.3%, `cl_loop`
            0.9%, `cl_cells` and its cells 1.3%, the rest 0.8% (MEASURED, one run). Its
            span path, `cl_reload` through `cl_drawn`, is 362 bytes, more than the
            68030's 256-byte instruction cache: a drawn span's lines evict the loop's
            (step 34). Fitting it means about 110 bytes less code on that path.
         5. The entry, its checks and the exits, 0.9%.
         None is a cheap win now: the stores are one per cell, and the decode and the head
         run once per packet and per span.
      2. The polygon objects in the explosion window: FLIGHT.OVL+1C288 is 21.5% inclusive
         (405 calls, about 40 a frame), under the object draw +15D80 (17.6%; MEASURED, the
         image of `7ebfbb9`, `tools/profile_tree.py`). Not one hot routine but a
         dispatcher on the primitive's type byte (FF, 40/41, 80/81, 82/83, 1-7) into about
         5 KB of handlers (+1C3DD to +1D6AC), so no single native takes much of it. Its
         pieces:
         1. Its own code, 3.3%, spread thin: the hottest instruction 0.1% (MEASURED, at
            `c4ef877`). No target by itself.
         2. The edges +21DF8, 4.6%: 3.6% already in the `edge_project` native.
         3. The edge emitter, 3.8%: +20873 (2.6% inclusive, 1,618 calls) with its steppers
            +1F751 1.1%, +1F7EF 0.5% and +1FC72 0.4%, and +20768 (1.2% inclusive). It
            appends each edge's per-line records to the span lists (`[2DBA]`, the line
            heads at `D016h`) that the scanline walk reads. Called from the two handlers
            below. Blocked like the track find (3.1 below): its row (+20873..+20ADA and
            the steppers, which only it calls) takes in the record append +1EE40, whose
            loop head +1EE6D 13 call sites outside the row also reach (+1EB4A, +1ED1B,
            +2022B and others; DERIVED from `build/gen/FLIGHT.OVL.ir` and
            `poll-points.csv`). Needs the same fix as the track find.
         4. The handlers that call the emitter, their own code: +202C0 1.8% (439 calls)
            and +1E900 1.1% (718 calls, with +1EE40 0.4% under it).
         5. +21CDA, 1.6% (0.7% its own), and the `vertex_transform` native under +20D5F,
            1.6%.
         6. Smaller handlers, 4.4% together, none above 1.2%: +1DBE3 1.2%, +1D846 0.8%,
            +1D6AF 0.8%, +212F5 0.6%, +2100F 0.6%, +1D7A5 0.4%.
         In the nebulae window +1C288's own code is 2.4%.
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
            Parked (owner decision 2026-12-14): a native of +007DE..+00904 passed its x86
            oracle tests and plants and cut the driver to 7.2% of the window (MEASURED, one
            run), but host lockstep cannot replay it. Its row's body takes in the shift
            helper, which +0310F, +0313E and +0A56 also reach. With the translator at
            d4f037b, that helper's loop head +04EEE leaves the sync set for every caller,
            and the reference's interrupts there are deferred to the row's end, which those
            callers never reach: lockstep from boot stalled at interrupt 1,788 of 32,215
            (MEASURED). AmigaXDev's c974729 keeps such shared heads, but then the reference
            counts the visits the native skips: stalled at interrupt 93 (MEASURED). Needed:
            a row calling private copies of shared callees, and the reference tracer neither
            counting nor delivering at those heads while a row runs, with the references
            re-recorded.
         2. The per-tick player loop +017E0, 0.9%: eight players of 34h bytes, 32-bit
            position arithmetic in register pairs and a DIV per tick.
         3. Reading events, 1.8%: the variable-length delta +01DBE (1,207 calls), the MIDI
            event decode +025DC (572) and the dispatch +02D74 (492).
         4. The rest, about 3.7%, spread over the note, instrument and OPL routines.
      4. The arrival from hyperspace at the start of X-Wing mission 4 of 6,
         `tools/perf_film.py --scene hyperspace`: 600 fields from the cockpit's first frame
         (field 9,785) in 6 captures, each field's view from `tools/route_shots.py --from
         9700 --every 4` shots (MEASURED, the 68030 model, the image of `d78b2c2`, one run).
         1. The cockpit with the hyperspace streaks, the jump (106 fields) and the
            slow-down (119): 100 ms a frame, against 28 to 44 ms in the outside views and
            48 ms in the cockpit after the jump. The scanline walk (`compute_walk.s`) 29%
            (12% after the jump), the generated FLIGHT code 27% (+1C288 3.5%, +1E900
            2.3%), the C2P 12% (4.5% after the jump), the audio 9%. A target (owner
            decision 2026-12-14), the frames with the longest streaks first: 10 fields
            (200 ms) at about 3,150 spans a frame against 790 at the jump's start
            (`tools/perf_frames.py`). Their costs at `b9d27c6` (MEASURED, 7 frames): the
            walk 36% (edges about 19%, the span emitter about 18%), the edge emitter's
            routines (+1F7EF, +1F751, +1F88F, +1F934, +20873, +1FC72, +1EE40) 9%, none in
            normal flight (blocked, 2.3 above), the C2P 10%, the span sorts 6.8%. Taken: the
            VRAM marks once a line (perf-method step 35), the span sort's insertion by
            record size (step 36, 1.6% of a worst frame), the short fills (step 37, 1.1%),
            the resolver checkpoint (step 38, 1.1%), the edge merge and span emitter (step
            39, the walk 1.8% a span). Steps 35 to 39 took about 4% off a worst frame;
            saving one field of a 9-field frame needs about 11% (DERIVED). The plan, in
            order:
            1. Profile the generated FLIGHT code in the worst streak frames (about 25%
               of them, not yet broken down; one `perf_film --scene hyperspace` run,
               captures 1 and 3, by routine and caller): a single hot routine is a
               candidate for a native (its oracle and lockstep as usual; not one of the
               edge emitter's routines, blocked in 2.3 above).
            2. Then choose between that native and the walk's data-form rewrite: the
               walk's lists and span list held as host pointers in registers, the
               guest's variables ([2F1E], [2F20], [2F28], [2F44], [2F46]) written back
               once a line or at an exit instead of once an edge, through the resolver
               checkpoint's contract (`CKPT`, `sw_back`). Estimated 20 to 30% of the
               walk, 7 to 10% of a worst frame (INFERRED); a large change, with new
               plants and the full lockstep set.
            Not planned: the walk's code layout for the 68030's 256-byte instruction
            cache. Its hot path is several times the cache, so a layout moves the misses
            around (step 39's blocks moved -36% to +26% with no layout aimed): a few
            percent of the walk at most, undone by its next change (INFERRED).
         2. A 23-field hitch (0.46 s, no frame) where the outside view returns to the
            cockpit: the cockpit redrawn by the RLE blit +1ABFE (its `rep stosb` +1AC64
            10.3%, the decode 6.3%) and the VRAM write tracking that its stores pay
            (`vram_span`, `rt_vram_mark`, `vram_seg` 19.5%), the scanline walk 15.7%. A
            target (owner decision 2026-12-14).
         3. A 77-field stretch (1.5 s, 7 frames, black from about 10,287 to 10,312) at the
            jump's end: a file load (code outside the image, the OS and FS-UAE's host
            directory filesystem, 12.8%; `rt_int21` 5.9%, `beginIO` 4.4%, `getc_loop` 2.7%),
            whose time on a real drive differs.
   5. Bring the intro on `a1200-040` closer to DOS timing. MEASURED on `ede574a` with
      the Sound Blaster build, `amiga/run.sh`'s `FASTYES.CFG` and no keys. From the first
      LucasArts frame to `m02i-intro-played`, DOSBox-X took 361.6 s, the 040 preset
      488.3 s and the 030 preset 373.5 s. The 040 figures below are from the production
      image. The buffered timing build reproduced the ranking on the 040 and supplied
      the 030 control. Durations run from the first to the last matched frame in each shot.

      | Shot | DOS frame numbers | DOS (s) | `a1200-040` (s) | `a1200-030` (s) |
      |---|---:|---:|---:|---:|
      | Star Destroyer patrol near Turkana | 734–1027 | 30.0 | 36.2 | 30.0 |
      | TIE attack on the Rebel fleet | 1185–1445 | 26.6 | 34.3 | 26.4 |
      | Admiral Ackbar on the bridge | 1563–1639 | 7.8 | 15.2 | 7.7 |
      | X-Wing preparations in the hangar | 1640–1740 | 10.3 | 13.2 | 10.2 |
      | X-Wings launch from the Independence | 1741–1881 | 7.2 | 14.2 | 7.1 |
      | Rolling credits | 2332–3518 | 121.4 | 181.9 | 120.5 |

      1. Make the timing comparison repeatable. Add an intro mode to the timing
         fixtures in `tools/frame_interval.py` and `tools/perf_film.py`. Use both
         copy-return sites (FRONTEND.OVL+0E602 and +0E654) and stop at +01C82.
         Group passes less than 5 ms from the first pass on DOS and use the same
         ordered calls as Amiga anchors. Check the call sequence
         and the endpoint in both runs. Buffer Amiga stamps through the measured window
         and dump them afterwards. Record scene duration, median and p95 frame interval,
         time between shots and picture-to-speech offset at matching cues. Pair Sound
         Blaster starts by sample identity and record overlaps or missing cues. Keep a
         few matched screen and palette captures to verify the shot boundaries and
         relate the copy stamps to frames actually shown. Use the named PAL presets
         for timing. Compare the 040 with only its MMU setting changed, then vary its
         configured 25 MHz clock in a separate control if needed. Use instruction
         profiles on the supported 030 profiling build to locate routines and beam
         brackets on the exact 040 preset to price them there.
      2. Check the shared screen-copy path first. The credits issue 1,187 updates of
         200×200 at x=60 (MEASURED, DOS rectangle probe). The caller splits each into
         two copies at the 100-line boundary. `screen_compare` accepts width 320 only,
         so those copies run the generated row loop at +16638, including repeated
         compares and ES changes for differing words (DERIVED from FRONTEND and
         `src/runtime/compute_screen.s`). Ackbar issues a width-292 strip every frame
         alongside a width-320 rectangle, and the hangar preparations use both full-width
         and narrower updates (MEASURED). Count entries, decline reasons, changed
         words, VRAM marks and converted pixels for all three. If the strided compare
         accounts for a substantial part of the gap, extend `screen_compare` with a
         checked native for the observed even widths, starting with 200 and 292.
         Walk rows with host pointers, compare longs and write only the original's changed words.
         Resolve contiguous EMS windows and mark only affected spans. Add the odd-width
         byte path only if the hangar measurements justify it. Check the alternate
         return at +16685, row ends, EMS boundaries, overlapping ranges and the original's
         registers, flags, stack and write coverage. Compare the same credits frames,
         Ackbar markers and hangar frames with and without the change.
      3. Profile the remaining animation work. For the **Turkana patrol** and **TIE
         attack**, measure the existing `screen_compare`, `sprite_decode` and
         `sprite_draw` paths, their generated fallbacks, and C2P on matched frames.
         Include the patrol's busy full-screen frames and the attack's laser and
         explosion spikes, using the 12,540-byte sample anchor in `--scene laser`.
         Compare native declines and EMS refills per sprite, pixels decoded, marks per
         row, converted pixels and time in Sound Blaster and FM service. Fix the largest
         measured common cost once, then remeasure both shots and the hangar.
         For **Ackbar**, if the strip fix leaves a gap, price the animated bridge
         background, sprite work and speech service separately. For the **launch**,
         compare draw, video conversion, ready-to-show wait and audio on the same
         frames. Its DOS mean is 51.1 ms, about half the other scenes' 102 ms, so
         check presentation on two- and three-field intervals as well as total shot
         time. If the guest has finished drawing and misses that cadence, trace the
         queue and redundant conversions before changing any draw routine.
      4. Trace cut delays from the last old frame to the first new frame. Start with
         Ackbar (3.46 s vs 0.83 s DOS), the wide hangar (3.28 s vs 0.82 s) and the
         hangar preparations (3.26 s vs 0.79 s). The three spend 0.14–0.26 s in the
         Amiga OS I/O windows (MEASURED). Time file reads and EMS mapping, translated
         resource decode and scene setup, palette fade steps, PIT and VGA retrace
         waits, and presentation of the first new frame. Trace the same phases on DOS
         to account for the original waits. If reading dominates, check repeated opens,
         read-ahead and handbacks. If setup dominates, profile the common loader or
         decoder. If fades or waits dominate, compare DAC updates, PIT ticks and
         3DAh status against DOS before fixing the service or redundant display work.
         Recheck the cuts into the Imperial bridge, the X-Wing logo and the credits
         against the same phase breakdown. Preserve the guest's fade and speech scheduling logic.
      5. Finish the credits as a separate throughput check after the last speech cue.
         Profile the start, densely filled middle and end after the screen-copy change.
         Separate scroll and glyph work from compare, dirty tracking and conversion.
         If the scroll or glyph loop is still hot, use its DOS entry states to price a
         guarded wide row or span operation. If presentation is hot, check whether
         the two copies cause extra conversions of the same rows and track the affected
         spans on both display buffers. Remeasure the full 121.4 s DOS window and
         verify the scroll steps, palette, music, skip and handoff to copy protection.
      6. Validate each accepted change on matched frames and cuts, then run the full
         intro on both presets. Use the DOS durations above as the comparison and the
         030 shot durations as a control. Keep changes whose repeated measurements
         move the affected shots or cuts closer to DOS. Report the remaining gap and the
         change in picture-to-speech offset through the last spoken scene. Use the
         zoom and crawl as cadence controls. Preserve frame order and the original
         PIT and Sound Blaster behavior. Run the affected x86 oracles, guards and
         sabotage checks (`t-screen-compare` and `t-sab-screen-compare` for the copy),
         the `m02i-intro-played` lockstep and relevant replay checks, and
         `test-amiga-speech` for changes before the credits. Record the measurements
         and their method in [perf-method](perf-method.md).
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
