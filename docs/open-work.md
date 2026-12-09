# Open work

Steps of the [port plan](port-plan.md), in order. The repo rules (P0),
the reference loop (P1: `make dos-reference` passes 21 pinned milestones, the combat film
m17 among them), the static and live map (P2), x86 semantics (P3: `make test-x86`), the 68020 backend (P4: `make test-m68k`) and the
first vertical slice (P5: `make test-amiga`, the Amiga replay and the host lockstep to m01)
and the whole game (P6: host lockstep and the Amiga replay over every pinned milestone,
gate 6) are in place, and P7's music and prerendered effects play on Paula (`make gates-audio`,
`make test-amiga-audio`, `make t-amiga-sfx`). Host lockstep to a flight milestone resumes
from a save at the flight's start (`make t-resume-<milestone>`). P9's releases are packaged
(`make release`, [release](release.md)) on reduced gates: 0.1 on its own (owner decision
2026-11-19), the latest, 0.5, on 0.4's (owner decision 2026-12-02).
P10, worked ahead of P8 and P9 (owner decision 2026-11-20), is done: the Sound Blaster build
(the default since 2026-11-27, when the owner dropped the AdLib setup) matches the Sound Blaster references' DSP commands and blocks
in host lockstep over every pinned milestone, the exit included, with the AdLib gates
unchanged, and plays the intro's speech on Paula on the 68030 (`make test-amiga-speech`;
[translator design](translator-design.md), Speech); the pinned milestones are its speech
scenes (owner decision 2026-11-22, [DOS reference](dos-reference.md#sound-blaster-p10)).

1. P8, speed ([port plan](port-plan.md#p8-speed-gate-7)): the fidelity checks it reruns at
   every step resume from a flight's start (`make t-resume-<milestone>`), and its combat
   window is the combat film, m17 (owner decision 2026-11-19). The instruments are in place
   ([perf-method](perf-method.md)): the meter over m06, m12, m13 and m17, its plant caught,
   the cost model fit on the 68030, and the combat film's frames fixture, 360 ms per frame
   on the 68030 model.
   P8 ends with steps 13 and 15 below done (step 14, the C2P, is done), the film measured as it then stands (owner
   decision 2026-12-01, `docs/design.md`, which replaces the 100 ms target). Step 2, the
   EMS guard's cache, brought the film to 320 ms, step 5, video stores through DS unchecked outside listed code, to 280 ms, step 6,
   the EMS guard's cache hit checked inline, to 260 ms, and step 11, video stores through
   SS unchecked, to 240 ms ([perf-method](perf-method.md#steps)). The intro has no target yet (the owner's to set).
   Whether the film's playback costs what the same flight would live is still open: m13's
   window shows another scene.
   Where the film's cost lies, in step 2's m17 meter: generated code 85.4% of the model
   cycles, about 61% of that in code bytes (DERIVED from the meter's counts and weights).
   The EMS ES guard ran 1,785,854 times with 861,401 flag saves around it, about 5.5%, and
   `rt_ems_es` takes 6.75%.
   A second window, the frames fixture's intro scene ([perf method](perf-method.md)): the
   intro's full-screen Star Destroyer scene runs at about one frame a second on the 68030
   model, the rest of the intro at about seven
   (MEASURED: 2 presents in a 100-field profile from field 10,000 of the Sound Blaster
   image's intro; poll points 0.7%). The compare-and-copy FRONTEND 1A5E:0119 is native
   since step 13 (the scene's frame 440 → 200 ms), and so is the sprite decoder FRONTEND
   1B58:007A (+174DA; 200 → 120 ms, and walking each sprite once since step 16, 120 →
   100 ms, [perf method](perf-method.md#steps)); the two natives and their helpers now
   take about 48% of the scene's profile.
   The steps, the biggest priced win first (the order agreed with the owner 2026-11-23,
   re-ranked at step 9's profile 2026-11-25).
   Each is one commit with its meter and frames figures; below about 5% the frames fixture
   cannot resolve a step and the meter decides.
   3. Instruments. The film is re-profiled for the costs only the Amiga has: C2P, the present
      and the FM render. The reference's own frame interval is the ceiling: in the intro
      103 ms in every scene but one (median over 3,519 frames, 51.5 ms in one stretch of
      141; the game waits on a timer, DERIVED from the same pace at 0 and 6.8 sprite
      decodes a frame; MEASURED), in the film still open. An intro meter window (which
      milestone: the owner's choice).
   13. Hand natives (owner decision 2026-11-25, `docs/design.md`), each with its
       `annotations/hle.csv` row and oracle (the intro's compare-and-copy and sprite
       decoder, sprite draw and bitmap zoomer's draw, its scaled sprite row and cell operand patcher, its vertex transform, its edge
       projection, its coverage scan and its starfield done; the line loop and scanline walk's
       native in, the span sorts inside it):
       - FLIGHT's scanline walk (`span_walk`): the native runs the frame's line loop
         (each line's edge lists built, filtered, merged and sorted, then the walk), its
         cursors, X and top surface in registers and the surface resolver inside it up to
         its plane test (the film's 60-frame window 592 -> 582 -> 570 fields; MEASURED,
         [perf-method](perf-method.md#steps) steps 20 and 21). Left: the surfaces' objects
         as host pointers in the walk's edge and depth paths, and the sort (`span_sort`,
         1.6% of the film's capture: the keys gathered and the records moved). Not
         worth it: the emitter's span-list cursor as a host pointer (its labels 1.64% ->
         1.71%, the window 580 -> 581 fields: a call walks one or two entries, fewer than
         its setup pays for; with the entry checks reworked, its merge labels 1.04% ->
         1.11%, the entry read twice: MEASURED, [perf-method](perf-method.md#steps)
         step 25), nor the line's rest (+22CCB..+22D2F) with the emitter on registers
         set up and written back each line (the Enter Sim capture's region 5.54% ->
         6.16% at best: a line's entry and exit cost more than the original's whole
         loop; MEASURED, step 27). The owner's full redesign (2026-12-08) therefore
         holds the walk's state in registers across the frame's lines and the event
         loop's emitter calls, set up once an entry, with step 27's register code as
         its base;
       - the rest of the scaled sprite draw (`sprite_row` in: FLIGHT.OVL+235FE 6.2% -> 0.8%
         of the film's window, the native 3.5%; MEASURED, [perf-method](perf-method.md#steps)):
         the cell walk's fills (+24A4F, 1.2%; 3.4% of the nebula's window) and the
         per-orientation step routines. The clipped rows (+237CF) as native code did not
         pay ([perf-method](perf-method.md#steps) step 28: the generated loop's 2.8% of the
         nebula's window against the native's 2.7%; MEASURED). Storing a span from the cell cache in the native
         did not pay ([perf-method](perf-method.md#steps) step 22: about 40% of spans miss
         the cache, which the cell patcher drops each sprite; MEASURED): the lever is the
         patcher keeping the cache's records valid as it writes the operands, a change
         to the cell cache's contract (`translator/smc.py`);
       - in-game windows as the measure (owner decision 2026-12-06, `docs/design.md`):
         `tools/perf_film.py` windows of a mission's flight anchored to the flight's own
         frames, a nebula in view (the owner's play: the sprite draw 26% there) and a large
         ship close. Not replayed state: two runs of one image differ by 1 to 4 fields at
         each checkpoint of the route and in what the cockpit shows (host-timed loading;
         MEASURED, `tools/route_shots.py`), and no clock-seeded random choice runs on the
         way in (the C library's srand and rand and FLIGHT's seed routine +28567 never run
         before the first historical mission's flight; MEASURED by GDB stops), so a window
         is judged over repeated runs. The film room's Enter Sim (owner, 2026-12-08) enters
         flight from the film's own scene, the same in two runs (`tools/perf_film.py
         --scene sim`, `docs/perf-method.md`). Left: which mission shows a nebula, and
         whether its place varies;
       - the natives that break the native-code rule (owner rule 2026-12-05, `AGENTS.md`),
         each to be redone as 68k code or its measured cause recorded: `span_walk` runs
         the original's instructions in its order (its source says so; `sprite_row`'s
         packet loop and `edge_project` are 68k code). `sprite_row`'s walk loop keeps its
         form for its callee, the generated cell walk (`smc_walk`): the walk decodes cells
         only up to the RET the loop plants at the span's end and restores after it,
         returns through the guest stack's word (7F62h) and stores through DS as
         `lower.putseg` loads it, and every register but d6, d7 and a0 holds guest state at
         the call, so the CS and DS bases stay in a stack frame. In the Enter Sim window the
         loop takes about 2.1% (`sr_head` 0.72, `sr_ds` 0.79, `sr_planted` 0.20,
         `smc_walk_wb` 0.26, `smc_walk` 0.07) and the cell walk's fills 1.31% (FLIGHT.OVL+24A4F,
         already run-length longword fills from its records; MEASURED, `tools/perf_film.py
         --scene sim --keep-capture`, `tools/profile_report.py --top 400`); the one way past
         the contract, spans stored from the walk's records, was measured as no gain
         ([perf-method](perf-method.md#steps) step 22: about 40% of spans miss the records);
       The Macintosh survey found no donor for them ([Macintosh donors](mac-donors.md)).
   15. The 68040 check and gate 7. Release 0.4 runs correctly on a real A1200 with a
       68040 at 40 MHz and 32 MB of Zorro III Fast RAM, flight included (owner,
       2026-12-01). On the emulated 68040 (`tools/perf_film.py --cpu 68040
       --no-profile`, FS-UAE's 68040 without a cycle-exact preset, the image of
       `0bbb84e`): the combat film median 160 ms, mean 154.6 ms, 456 fields (the
       68030 model 180 ms, 555 to 559 fields), the Enter Sim window median 60 ms, mean
       65.8 ms, 194 fields (the 68030 model 80 ms, 222 and 233; MEASURED, one run
       each). Left: a play of the final P8 image on the 68040, and gate 7's checklist.
   17. Sound Blaster blocks kept in Chip RAM (owner, 2026-12-02): the Chip cache of
       converted blocks is in, 512 KiB ([translator design](translator-design.md), Speech:
       play). Left: its budget, the owner's call (the game's 108 clips are 1.3 MB,
       BLAST.LFD and SFX.LFD 367 KB of them; MEASURED: the LFD files' BLAS entries), and a
       hit measured in the game: every block the references start to m12, m14 and m17 is
       a different one (address and length; MEASURED, `tests/host_run.py`
       `reference_blocks`), so no pinned window hits, and a hit's cost, the check's Fast
       RAM reads, is INFERRED.

   18. The flight's top costs in the owner's play (2026-12-04): PC samples of three 15 s
       windows of a historical mission, a nebula, a large vector ship and a hyperspace
       jump, 1,687 samples pooled; FS-UAE's 68030 at full speed, not cycle exact, so the
       shares are indicative and below about 2% are noise (MEASURED; the method in this
       step's commit). The image was the tree at `7a2f625` with the object scan native,
       not taken, added. Ranked by pooled share, the range over the three windows after it:
       1. FLIGHT's scanline walk, 21.5% (17–28%): the `span_walk` native, its span sorts,
          `vram_span` and +22541's setup; step 13's redesign.
       2. The scaled sprite draw, 12.9% (0–26%, the nebula the most): the cell walk's
          fills +24A4F 4.5% (8.2% in the nebula), the largest generated routine in play,
          +235FE 1.5%, and the `sprite_row` native 6.1%; step 13's rest of the draw.
       3. The C2P, 7.9% (7–9%).
       4. The music driver, 7.2% (6–10%), spread over its routines, +017E0 the most (1.8%),
          with the OPL waits native in.
       5. Loading in hyperspace, 6.1% (16.6% of its window): XWING.EXE+02670, the C
          library's byte read from a buffer, 4.2% of the window; FLIGHT.OVL+30EF8, the
          file loader around it, 7.0%; and the refills through `XWing::beginIO` and INT
          21h. Native since (`getc_loop`, owner decision 2026-12-04): the byte loop copies
          a run of the buffer in one block, the refills stay generated; its gain is not
          measured (the meter's windows hold no load).
       6. The polygon and object routines still generated, about 6%, none above 1.2%:
          +1C288, +26A20, +1D846, +1A1FE, +03710, +1F751.
       7. The starfield native, 3.6%.
       8. The coverage scan native, 3.1% (6.0% in the nebula).
       9. The edge projection, native and its generated callers, 2.8%.
       10. The proximity native, 2.3% (4.1% in the nebula).
       The object scan +06344 took 1.2% with its native in, outside the ten. Items 7 to 10
       and parts of 1 and 2 are natives already, and a native that transcribes the
       original saves at most about a fifth of its routine without moving the frame time
       ([perf-method](perf-method.md#steps)), so their gains need other algorithms. Beside
       the frame: entering the flight. The effects' prerender is at the game's first start
       (210 fields of capture and 682 of render on the 68030 model, then `sfx.cache`,
       loaded in 10 fields after; none with digital effects on), and the hold left before
       the first flight frame is 92 fields in FRONTEND's hangar exit and 94 in FLIGHT's
       resource reader +18856, 178 before its chunk copies went native (`chunk_copy`,
       `chunk_copy_4a`, owner decision 2026-12-05; MEASURED: FS-UAE probes of the fire
       scene's keys on the 68030 model, the first flight frame at field 9357, 9431
       before). Whether P8's end
       waits for this step is the owner's call.
   19. The shared iteration tools (owner decision 2026-12-08, with the shared translator;
       AmigaXDev's `docs/shared-x86-translator.md`, Fast iteration): checks through
       `amigaxdev.ledger` and the host milestones selected by `x86tr affected`, its rule
       in `AGENTS.md`. Left: the host lockstep reads the translator and every annotation
       itself, not only through `build/gen` (`tests/rep_replay.py` generates its
       diagnostic REP image; MEASURED, an audit hook on m01), so a selection that compares
       `build/gen` alone could skip a milestone whose diagnostic image changed; it needs
       that image's generated directory compared too, or the image built from `build/gen`.

   The census puts about 28% of the film's generated model cycles in translation
   overhead (DERIVED), but the smaller translator items, priced at under 4% of m17, are
   dropped (owner decision 2026-12-04, `docs/design.md`), and the ES guard's cache hit on
   the main path cost m17 3.2%
   ([perf-method](perf-method.md#steps)); the film's further gains need the natives.
2. P9's gate 8 ([port plan](port-plan.md#p9-release-gate-8)), after P8. In place: the
   archive allowlist and original-bytes scan, the version strings, the reproducible image,
   the installer's seven modes and the Workbench start (each release's gate, [release](release.md)),
   and save and exit (`make test-save-exit`, 2026-11-23). Still open:
   - the CPU matrix on the final image: it passed under WHDLoad on 0.2's sources
     (2026-11-23, [WHDLoad](whdload.md#tests)), and 0.3 to 0.5 ran the `a1200-030` preset
     only; the start without WHDLoad has run on the 68030 only;
   - WHDLoad on 8 MB Fast: the slave reserves 8.5 MiB of ExpMem, and on 8 MiB of Zorro II
     WHDLoad refuses it with DOS error 103 ([WHDLoad](whdload.md#memory));
   - Fast RAM in flight: the low-water marks (2026-12-03, 1,423,080 bytes Fast and
     1,321,976 Chip free at the lowest) cover the logo, the intro and the attract sequence,
     not the effect prerender at the start (since 2026-12-05) or `sfx.cache`;
   - the minimum Fast RAM without WHDLoad, which the ReadMe is to state;
   - the input scenarios (`KEYS` feeds `Input.cpp`, not the hardware) and the joystick:
     the port reads no joystick, as the reference has none (port 201h reads FFh), and the
     gate's real-hardware pass names analog and digital joysticks;
   - speech in flight on the Amiga: blocks in the EMS page frame play with the frame's
     pages copied in first (`sb_play.c`), but no Amiga test plays one, as the Amiga replay
     of the Sound Blaster build stops at the first DSP status read, m01's included, which
     it records none of (`plat_dsp_status`; MEASURED, `make test-amiga` at m01);
   - a real-hardware pass: release 0.4 ran correctly on a real A1200 with a 68040, flight
     included (owner, 2026-12-01; step 15); the gate's mouse, analog and digital joystick
     checks are left.
   Acceptance: the P9 gate in the port plan.
