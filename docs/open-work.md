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
   12. Smaller translator items, priced on step 11's m17 meter with
       `tools/overhead_census.py --match` and the meter's forms (DERIVED; the owner's call
       which, if any, to take): the DF test before each string instruction with its
       branch, 0.60% of the generated model cycles (277,303 tests; six STD sites, so
       dropping it needs DF proved clear at the site); the return check after each near
       call, 0.9% (needs the callee's return proved); string flags through `G_FL`, part
       of its 0.64% of stores and 0.37% of loads (SCASB and SCASW about a third of the
       executions); REP's fixed setup at short counts, part of REP MOVSW's and REP
       STOSW's 1.53% (MEASURED, the meter's forms). An index address that repeats the
       one d7 holds is already dropped within a run (`translator/reuse.py`, R13).
   13. Hand natives (owner decision 2026-11-25, `docs/design.md`), each with its
       `annotations/hle.csv` row and oracle (the intro's compare-and-copy and sprite
       decoder, sprite draw and bitmap zoomer's draw, FLIGHT's span sorts, its scaled sprite row and cell operand patcher, its vertex transform, its edge
       projection, its coverage scan and its starfield done; the scanline walk's first native in):
       - FLIGHT's scanline walk redesigned (`span_walk`, committed as a base: m17's meter
         −1.15%, the film no gain, the native 8.9% of its window spread evenly over its
         instructions; MEASURED, [perf-method](perf-method.md#steps)): the line's variables
         held in registers through the line and the span lists as host pointers behind
         entry guards, the resolver's near path inside the native (its far call at
         +231FF the only exit); and the line setup around it (build, filter, merge, about
         1.7% of the film's window);
       - the rest of the scaled sprite draw (`sprite_row` in: FLIGHT.OVL+235FE 6.2% -> 0.8%
         of the film's window, the native 3.5%; MEASURED, [perf-method](perf-method.md#steps)):
         the cell walk's fills (+24A4F, 1.2%), the clipped rows (+237CF) and the
         per-orientation step routines;
       - the costs of a historical mission's flight (owner decision 2026-12-03), found by
         PC samples of the owner's play and priced by `tools/perf_film.py --scene fire`'s
         100-field profile at `2672703` (median 100 ms; MEASURED): the object scan of the
         per-frame update +06344 5.81% (17 calls, its loop +06B54 to +06B73; a native of
         the loop alone measured and not taken, [perf-method](perf-method.md#steps): its
         per-entry cost outweighs the passes' gain).
       The Macintosh survey found no donor for them ([Macintosh donors](mac-donors.md)).
   15. The 68040 check and gate 7. Release 0.4 runs correctly on a real A1200 with a
       68040 at 40 MHz and 32 MB of Zorro III Fast RAM, flight included (owner,
       2026-12-01). Left: the film's frame time on the emulated 68040 (the frames
       fixture), a play of the final P8 image on the 68040, and gate 7's checklist.
   17. Sound Blaster blocks kept in Chip RAM (owner, 2026-12-02): the Chip cache of
       converted blocks is in, 512 KiB ([translator design](translator-design.md), Speech:
       play). Left: its budget, the owner's call (the game's 108 clips are 1.3 MB,
       BLAST.LFD and SFX.LFD 367 KB of them; MEASURED: the LFD files' BLAS entries), and a
       hit measured in the game: every block the references start to m12, m14 and m17 is
       a different one (address and length; MEASURED, `tests/host_run.py`
       `reference_blocks`), so no pinned window hits, and a hit's cost, the check's Fast
       RAM reads, is INFERRED.

   The census puts about 28% of the film's generated model cycles in translation
   overhead (DERIVED), but the translator items left (step 12) are priced at under 4% of
   m17, and the ES guard's cache hit on the main path cost m17 3.2%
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
     not flight's effect prerender or `sfx.cache`;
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
3. The m08 key script against its references: `reference/milestones.csv` types m04's
   registration keys (`b r i g g i a enter`), but neither Sound Blaster m08 reference
   (2026-11-26, 2026-12-02) records them (12 key releases, the script's 20 presses without
   the mouse), so host lockstep to m08 runs out of releases (an ignored callback exception
   in `tests/host_run.py` `hit`) and diverges at the name's first key (INT 16h AH=0: AX
   3062h against the reference's 266Ch; MEASURED, `--sb-race` 2026-12-02). Until it is
   fixed, `--sb-race` never reaches a clip pause, and the IRQ 7 count of block ends owed
   (`rt_sb_playing`) has no race check; the callback's exceptions should stop the run.
