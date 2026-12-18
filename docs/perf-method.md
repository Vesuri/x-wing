# Performance method

P8's instruments and how its numbers are made. The method itself is AmigaXDev's
`docs/reference/measurement-method.md`: units, A/B discipline, pricing, budgets and the
traps that made measurements lie. The 68020 cost facts are in its
`docs/reference/m68k-optimisation.md`. The instruments are copied from Secret Weapons of the
Luftwaffe (`manifest/references.tsv`), whose `docs/perf-method.md` and `docs/speed-plan.md`
hold the reasons behind them. The steps and their gate are in the
[port plan](port-plan.md#p8-speed-gate-7).

## Machine

- **Measurement model:** the shared cycle-exact preset `a1200-030` (50 MHz 68030, data cache,
  2 MB Chip, 8 MB Fast) without its MMU (`--uae_mmu_model=0`). FS-UAE's profiler records no
  instruction on the 68030 MMU core, nor on a 68030 that is not cycle-exact (`amiga/debug.sh`
  without a preset). The game uses no MMU.
- **Emulator:** the native arm64 FS-UAE, pinned in `manifest/perf-tools.sha256` (relative to
  `~/.local/share/amiga`) and checked before every run. Numbers from another build do not
  compare.
- Emulated fields, never wall time. No warp.

## Instruments

- **Meter** (`tools/cost_meter.py`): the per-step acceptance. It is deterministic and
  layout-blind.
  - **Run:** `tests/host_run.py`'s lockstep check of a milestone (`--bypass`, and `--resume`
    from the save at the flight's start where the milestone has one), so every meter run is
    also a fidelity check. Any lockstep problem refuses the result.
  - **Window:** the milestone's first snapshot trigger to its last
    (`reference/milestones.csv`); for a milestone with one snapshot, the run from its
    start to it. The intro's window is m02i-intro-played (owner decision 2026-12-09):
    the logo and the whole intro, run from boot without the bypass. Its baseline
    (MEASURED, one run, the image at `f9f381e`, 15,392 s of host time): 288,438,762,979
    model cycles; generated and walk 129.9G (13.14 per guest instruction over 9,886,160,521),
    runtime 157.5G (54.6%), platform 1.0G; poll tests 1.24%; in lockstep with 105,456
    interrupts, 105,745 OPL writes, 44 Sound Blaster blocks and 5,097 presents, 0 problems. A C block hook (`tests/host_meter.c`) counts every
    translated block and taken transfer in it.
  - **Model:** per executed 68k instruction its code bytes, inside or outside a cached loop
    of at most 256 bytes; its data reads and writes; its taken transfers; and its mul/div.
    These are weighted by `tools/cost_model.json` into model cycles.
  - **What it measures:** the host image is the sync image, so its poll tests (which
    production does not have) are reported apart. Its REP instructions that an interrupt
    split in the reference run `tests/rep_replay.py`'s diagnostic lowering. Interrupts arrive
    at the reference's poll visits, so a guest wait loop runs the reference's iteration count:
    its cost is the reference's waiting, not work.
  - **Usage:** `--out A.json` per arm, `--compare A.json B.json` for the deltas per class and
    x86 form. `--plant-check BASE.json [--label L --nops N]` is the meter's control: NOPs at
    one generated label must add exactly their instructions, bytes and cost.
- **Frames fixture** (`tools/perf_film.py`, `amiga/perf_film.gdb`): a scene on the
  non-release Amiga image, the frame time the owner sees. At the profile's start and end it
  prints paula_out's counters (`PO_STATS`: restarts, timed, late, scans, ..., and for the latest timed start its field, line and the lines since the service before, `max_field`, `max_line`, `max_gap`).
  - **Film** (`--scene film`, the default): the combat film (m17). A `KEYS` script
    (`src/platform/amiga/amiga_platform.c`) goes from the intro to the film room and loads
    `COMBAT.CLP`. From P on its steps count published frames (`fN`), so the window starts
    at the same point of the film in every build. The window: the field at each of the
    next 60 visits to the frame label `FLT_1B7D2`.
  - **Intro** (`--scene intro`): the intro's full-screen Star Destroyer scene, with no keys.
    Its start varies by a few frames between runs, so the window is anchored to the
    scene's load: the first frame interval of more than 60 fields after present 1250, then
    100 presents on. The window: the field at each of the next 30 `plat_present` calls.
  - **Zoom** (`--scene zoom`): the intro's STAR WARS logo zoom, with no keys. The first
    bitmap draw (`FE_16A42`) marks the scene. The window is the next 30 draws. Earlier
    runs counted from present 57, which on the 68020 can include the preceding scene.
  - **Crawl** (`--scene crawl`): the intro's text crawl, with no keys. The first scaled
    row (`FE_7FB5E`) marks the scene. The next 30 visits to the crawl's draw callback
    (`FE_7F54A`) time complete animation frames. `--display-trace --no-profile --frames 24`
    logs the rectangles, cumulative DS fallbacks and the prepared bitmap's C2P calls.
  - **Speech** (`--scene speech`): the intro's first Sound Blaster block of at least
    1,000 bytes, with no keys. The call's emulated time, entry to return, from the beam
    position (VPOSR, VHPOSR) at both, gdb's stops outside it (interrupts and DMA inside
    it count); then no frames, and a 2-field profile from the return (the player's
    fields). A profile started at the call misses it (MEASURED: none of the call's
    instructions in a capture started at its entry with the cache; INFERRED: the capture
    begins at a field's start).
  - **Laser fire** (`--scene laser`): the intro's laser fire after the TIE fighters' pass,
    marked at the third start of its 12,540-byte sample; 30 `plat_present` calls.
  - **Fire** (`--scene fire`): the first historical mission's flight, firing. `FIRE_KEYS`
    goes from the concourse through the historical combat door, the briefing room, the
    combat briefing and the pilot assignment to the cockpit (up by field 10,500); the mark
    is at field 10,700, then a laser shot (the left mouse button; space does not fire)
    every 3 presents, 60 frames of `FLT_1B7D2` and the profile all inside the firing.
    Digital sound effects need `XWING_GAME_DIR` set to a tree whose OPTIONS.CFG is
    FASTYES.CFG (the fixture's default tree has them off). A script longer than the Shell
    takes (MEASURED: 629 characters "Command too long", 190 ran) goes to the game's drive
    as `KEYS=@KEYS.TXT`. MEASURED (fdd5436, one run each): with digital sound and without,
    median 100 → 100 ms, mean 96.9 → 96.9 ms, 286 fields; 18 blocks started in the window
    with it, none without (the positive signal that the lasers fired); without firing 73.2
    and 72.9 ms.
  - **Enter Sim** (`--scene sim`): the film room's Enter Sim (S) 5 frames into the playing
    combat film, `SIM_KEYS`: flight from the film's own scene (target T/F1 Alpha 3), the
    cockpit up by field 2,731 (MEASURED, `tools/route_shots.py`: two runs show the same
    scene, a field or two apart); the mark at field 2,900, 60 frames of `FLT_1B7D2`.
    MEASURED (two runs, `--no-profile`): median 80 and 80 ms, mean 75.3 and 79.0 ms, 222
    and 233 fields.
  - **Nebula** (`--scene nebula`): two scaled sprites, the X-Wing and a nebula (owner,
    2026-12-09): the combat film loaded in the film room and not played, Up held to turn
    the camera above the ship until the nebulae are at its top right, then Right held,
    the sprites turning, `NEBULA_KEYS`. The camera turns while a key is down and a key
    is held 5 fields, so the presses' fields set the turn: Up each 6 fields from 2,703
    to 2,805, Right from 2,811 (`tools/route_shots.py`, the view the owner's). No frame
    stops: the mark at 2,828, the profile over the 62 fields to 2,890. MEASURED (`c836562`'s
    image, one run, `--keep-capture`, `tools/profile_report.py --top 400`): generated code
    34.5% of the capture; the sprite row's and cell patcher's natives 9.3%, FLIGHT.OVL+235FE
    4.7% and the cell walk +24A4F 3.4%.
  - **Route scouting** (`tools/route_shots.py OUT --keys KEYS`): the fixture's machine, a
    PNG of the screen every 250 fields written while the run goes, for setting a route's
    key fields from what is on screen; the shots stay in `tmp/`.
  - **Output:** the window's frame intervals, then a 100-field instruction profile
    reported by `tools/profile_report.py`. The capture is deleted after the report.
- **Profile report** (`tools/profile_report.py CAPTURE ELF`): class, module, guest routine
  and instruction, and runtime shares of a `monitor profile` capture. The cycle-exact 68030
  leaves a few thousand cycles of a field to no record (the intro's capture: 1.17% of one
  field, 0.08% of the window). More than 1% of the window is refused, as is a field
  accounted beyond its cycles; the report prints the window's share and the worst field
  (owner decision 2026-11-23). It knows the Sound Blaster build's label prefix `AW`.
- **C2P bench** (`tools/c2p_bench.py`, `tools/c2p-bench/`, `make -C amiga c2p-bench`): the
  display's conversion alone on `a1200-030`, outside the game.
  - **`record OUT`:** the film's window on the non-release image: every present's
    rectangles and every conversion, into a workload that stays in `tmp/` (the film's
    geometry). The same run checks the conversion: a converted bitmap must equal the
    guest's window at four of its frames.
  - **`run WORKLOAD OUT`:** a bench image shows the game's display (8 planes, FMODE 3,
    the fetch window at $38–$B0) and converts into the bitmap not shown. It runs each
    variant over the workload five times, interleaved, and then over 20 full screens,
    timed with `timer.device`'s E-clock. The variants are the copy with
    `c2p1x1_8_c5_bm` (before step 14), the copy with Kalms' unmodified
    `c2p1x1_8_c5_030_2` through AmigaXDev's adapter, and `c2p_vga_030` reading the
    window.
- **Lowering cost** (`tools/lowering_cost.py`) and **call tree** (`tools/profile_tree.py`):
  per x86 form and per routine, inclusive.
- **Instruction ranges** (`tools/profile_report.py --range FIRST LAST`): the hottest
  instructions between two ELF symbols with their costs, counts and disassembly. Use
  the image that produced the `--keep-capture` file. `--draws LABEL N` keeps exactly
  N complete intervals between visits to the draw label inside the profile.
- **Overhead census** (`tools/overhead_census.py`): a meter result's generated cycles by
  role, each executed 68k instruction classed from the shapes the translator emits (the
  reversed address build, the EMS check and its out-of-line path, the video check and mark,
  the return check, flags, the sync image's poll tests, the guest's own work). Each label's
  model cycles are shared among its instructions by the cost model's weights, so the role
  totals are DERIVED; per label they equal the meter's.
- **Reference frame interval** (`tools/frame_interval.py MILESTONE [--from 0]`): the DOS
  reference's own pace, the ceiling of the Amiga's. A milestone's `tools/pc_run.py` run on
  the Sound Blaster machine (386 at fixed 30,000 cycles/ms), its keys, snapshots and
  bypass as `tools/reference.py` runs it, no poll points, with call probes at a site
  entered once a frame and at its steps' sites; entries under 5 ms apart are one frame,
  a gap over 300 ms ends a stretch, `--from 0` keeps the meter's window. MEASURED:
  - the intro (m02i, the compare-and-copy FRONTEND.OVL+165D9): 103 ms in every stretch
    between scene loads (3,519 frames, means 102.2 to 107.1 ms) but one of 141 frames at
    51.5 ms; the game waits on a timer, DERIVED from the same pace at 0 and 6.8 sprite
    decodes a frame;
  - the combat film (m17, `FLT_1B7D2`): in the meter's window (its 50 frames) median
    23.1 ms, mean 24.0 ms, range 19.8–29.4 ms; over the film's first 100 frames, before
    the keys, every interval 16.0 ms (a timer's pace, DERIVED from its constancy), and
    over all 243 intervals median 17.3 ms, mean 19.0 ms. The window's intervals above
    16.0 ms are the 386's work, not the wait (INFERRED).

### Full intro timing

Run the pinned Sound Blaster DOS reference and the named PAL Amiga presets with
`FASTYES.CFG`. Start in the repository with `. amiga/env.sh` and a fresh generation
(`make gen-fresh`). Choose new output directories for each run.

```sh
nice -n 10 python3 tools/frame_interval.py --intro
nice -n 10 python3 tools/perf_film.py tmp/intro-040 --scene intro-full --cpu 68040 --intro-image tmp/intro-image
nice -n 10 python3 tools/perf_film.py tmp/intro-030 --scene intro-full --cpu 68030 --intro-image tmp/intro-image
nice -n 10 python3 tools/frame_interval.py --intro --trace ref/dosbox/runs/INTRO_RUN/trace \
    --amiga tmp/intro-040 --amiga tmp/intro-030
```

`INTRO_RUN` is the `intro-...` run named by the first command. Both fixtures must
reach FRONTEND.OVL+01C82 (`m02i-intro-played`). The analysis checks all 7,608
copy returns at +0E602 and +0E654 in order. DOS calls within 5 ms of a frame's
first return share that frame. The Amiga uses the corresponding first-return
ordinals even when work on the two halves spreads over multiple fields. The
report includes scene durations, frame medians and p95s, gaps between scenes and
I/O fields within the gaps, using 20 ms per Amiga PAL field. Use `--mmu-off` and
`--cpu-frequency 40000000` in separate 040 control runs with the same image.

The isolated image uses the translator's diagnostic hooks before and after the
two copy calls. It buffers copy stamps, copper-list handoffs, Sound Blaster
requests and six screen/palette samples. GDB dumps them at the endpoint. Each
paired PNG shows guest VRAM and DAC at the last copy return for its frame.
`intro-report.json` also gives the next display handoff whose queued copy count
reaches that frame, including the queue and show fields. These are separate from
the selected VRAM images, since the field task may publish during guest draws.

DOS sound snapshots at ADLIB_W.IMS+05632 hold the programmed sample bytes before
DMA. The report pairs Sound Blaster requests by length and FNV-1a hash of the
unsigned PCM, including clips later interrupted. Repeated identities are paired
in order with preference for the nearest picture position. It reports unpaired
cues, nominal overlaps from length/rate and which Amiga requests displaced the
previous DSP timer. The cue offset compares device request time against the same
DOS picture anchor on each machine. A negative delta means the Amiga requested
the sample earlier relative to the picture. Paula's queued playback can start
later than its request. These traces include digitized effects as well as speech.

For routine attribution, add `--mmu-off --intro-profile` to a separate 030 run.
It takes a 100-field instruction profile after each of the six spot checks and
writes `profile-frame-*.txt`. Price copies on the exact 040 with the PAL beam
brackets already in the unprofiled trace (`copy_ms_per_frame` in the report).
These brackets include the diagnostic call overhead and any interrupt that
preempted the copy. The report excludes frames with inconsistent beam brackets
from copy-cost averages and counts the rejected brackets. It uses the field
stamps for cadence. Keep the profile run and all original-derived files in the
ignored output directories.

The fixture's first 040 survey matched all 43 DOS sample requests by payload and
found one extra Amiga request. The six checkpoint pairs show the same shots. Five
pairs have identical pixels and all six palettes match. The credits averaged
38.1 ms inside the two copy calls out of 153.6 ms per animation frame (MEASURED,
one 040 survey, 1,187 frames). The bracket covers the whole compare-and-copy call.

The survey took 361.45 s on DOS, 375.38 s on `a1200-030` and 490.94 s on
`a1200-040` from the first LucasArts copy to `m02i`. The MMU-off 040 took
472.02 s with the same diagnostic image, with 14.74 s of the difference in the
credits. Keeping the MMU and setting 40 MHz took 491.46 s (MEASURED, one run per
arm). All four Amiga timing arms matched the DOS copy stream. The six 030
instruction profiles each accounted for 100 PAL fields.

### Intro screen compare-and-copy

`screen_compare` takes even widths up to 320. Its strided path checks the
source, copy and screen address spans through the last pixel, including the
gaps between rows. It uses the existing EMS guard for the copy span. A row
compares in longs with a final word when needed and stores just the differing
words. It gives `rt_vram_mark` the first and last changed words of each row.
The original returns at +16685 with zero DX and CX, the row gap in BX and
the final ADD SI's carry. The native matches that state, including when the
last compare itself wraps SI before the ADD. Odd widths use the generated loop.

MEASURED with the full intro timing fixture against `0429fd3`. Each run matched
all 7,608 DOS copy returns in order. Copy times are whole-call means per
animation frame, excluding inconsistent beam brackets. The scene times include
every matched frame.

| Window | DOS (s) | 68040 before → after (s) | 68040 copy (ms/frame) | 68030 before → after (s) | 68030 copy (ms/frame) |
|---|---:|---:|---:|---:|---:|
| Full intro | 361.45 | 491.76 → 455.80 | | 375.38 → 374.80 | |
| Ackbar | 7.75 | 15.48 → 15.40 | 9.99 → 9.27 | 7.74 → 7.74 | 3.45 → 2.97 |
| Hangar prep | 10.23 | 13.04 → 13.06 | 10.09 → 7.46 | 10.26 → 10.22 | 5.81 → 4.14 |
| Rolling credits | 121.36 | 183.84 → 147.40 | 38.21 → 6.03 | 121.24 → 121.24 | 27.15 → 2.20 |

On the 040 the credits saved 36.44 s and still ran 26.04 s behind DOS. Hangar
copy work fell by 2.63 ms per frame with shot duration within one PAL field of
the baseline. Ackbar still took about twice the DOS duration. The six VRAM and
DAC captures were byte-identical within the measured pair. Five screens matched
DOS and all six palettes matched. The last matched Sound Blaster request had the
same picture-relative offset in both runs, 57 ms later than on DOS. An earlier
pair measured 182.16 → 147.06 s for the credits, using a build before the final
carry fix. Its credits mean excludes one inconsistent beam bracket.
On the 030, 93 pixels at the hangar checkpoint differed between arms. The
accepted build's checkpoint matches the repeated 040 baseline byte for byte.

Record the strided oracle entries from the original with `FASTYES.CFG` and
the EMS services log. The six snapshots cover the 292-pixel Ackbar strip,
both hangar widths (219 and 220), and both halves of the 200-pixel credits
rectangle. The hits count from the previous snapshot. The oracle checks the
recorded entries and synthetic boundaries in both EMS harness modes, with
registers, defined flags, stack, RAM and video write coverage at each return.
Aliased EMS views in the credits snapshots are checked for equal starting
bytes. The oracle allows accesses only where the copy uses each logical byte
through a single view.

```sh
nice -n 10 python3 tools/pc_run.py native-ccopy-m02i-intro-played \
    --adlib --services --polls build/gen/poll-points.csv --time-limit 600 \
    --snapshots 'entry0@FRONTEND.OVL+165d9#1,entry1@FRONTEND.OVL+165d9#50,entry2@FRONTEND.OVL+165d9#200,entry3@FRONTEND.OVL+165d9#500' \
    --exit-after entry3
nice -n 10 python3 tools/pc_run.py native-ccopy-strided-m02i-intro-played \
    --fastyes --services --time-limit 600 \
    --snapshots 'entry0@FRONTEND.OVL+165d9#3555,entry1@FRONTEND.OVL+165d9#196,entry2@FRONTEND.OVL+165d9#2,entry3@FRONTEND.OVL+165d9#1,entry4@FRONTEND.OVL+165d9#2217,entry5@FRONTEND.OVL+165d9' \
    --exit-after entry5
nice -n 10 make t-screen-compare t-sab-screen-compare
```

`tools/intro_copy_census.py DOS_TRACE PROFILE_DIR ELF` counts eight complete
frames after each of the three matched spot checks from an `--intro-profile`
capture. It counts the native entry and any decline branch, word and byte
stores to the screen, calls of the two mark routines inside the copies, and
converted pixels from C2P's width and row count. Use the diagnostic ELF that
ran and its recorded instruction profiles. Use the unprofiled 040 captures
for scene times and beam brackets. The 030 counts below use the candidate
before the final carry fix, which changed two stack offsets after the copy loop.

| 030 profiled frames | Copy widths (calls) | Declines before → after | Changed words on both arms | Copy marks before → after | Converted pixels before → after |
|---|---|---:|---:|---:|---:|---:|
| Ackbar, 1581–1588 | 292 (8), 320 (16) | 8 → 0 | 65,457 | 16 → 16 | 1,024,000 → 1,024,000 |
| Hangar prep, 1691–1698 | 320 (16) | 0 → 0 | 12,364 | 16 → 16 | 960,000 → 1,024,000 |
| Credits, 2701–2708 | 200 (16) | 16 → 0 | 23,293 | 23,293 → 750 | 912,256 → 1,024,000 |

The sampled Ackbar strips wrote zero changed words. The eight hangar frames
exercised full-width copies. The 220-pixel path is covered by the DOS entries
and the full-shot timing. The 219-pixel path remains generated.

The copy oracle passed 108 runs and caught all 11 plants. The compute contract,
code-write and IRQ-row checks and their plants passed. The generated poll set
matched the baseline byte for byte. The ordinary 040 image passed the speech
smoke test with 45 blocks started at `m02i` and 32 blocks ended by the last probe.

### Intro animation work

Run `tools/perf_film.py --scene intro-full --cpu 68040 --intro-phases` on both
images and pass the resulting directories and DOS trace to
`tools/intro_display_phases.py`. The mouse poll stamps a ready frame after
copying its pixels. The platform brackets its dirty-row conversions and
records their pixel count and the display serial. The report joins these to
the same DOS copy ordinals and the copper handoff. It counts the fields
between consecutive matched handoffs and keeps the ready-to-convert wait
separate from conversion and the queue-to-show interval.

Take 030 instruction profiles with `--cpu 68030 --mmu-off --intro-profile`.
Run `tools/intro_copy_census.py DOS_TRACE PROFILE_DIR ELF --animation` on the
retained captures. It counts eight copy-delimited intervals after each scene
anchor, classifying the native's return, decline or continuation at its
caller. It also counts source refills and EMS guards, pixels written to the
scratch buffer and visible destination, compare-and-copy marks, and converted
pixels. To include the TIE attack's spikes, record `--scene laser --frames 0
--keep-capture` with `FASTYES.CFG` and pass its profile to `--laser-profile`.
The third 12,540-byte laser request falls at DOS frame 1361.

The 100-field profiles of the step 2 image gave the following shares
(MEASURED, 030 MMU off, `tools/profile_tree.py --frame FE_0E602`). The sprite,
copy, bridge background and C2P columns include callees. The FM column sums
the self costs of `fm_field`, `render`, `push_frame`, `channel_levels`,
`eg_advance` and `po_field`. The Sound Blaster figures cover `sb_field` and
the guest PCM block submission, where reached during the capture.

| Profile anchor | Sprite decode | Sprite draw | Compare and copy | Bridge background | C2P | FM | Sound Blaster |
|---|---:|---:|---:|---:|---:|---:|---:|
| Turkana, frame 800 | 17.47% | 0.00% | 5.85% | 0.00% | 17.38% | 6.75% | 0.01% |
| Third laser request | 30.34% | 1.72% | 6.31% | 0.00% | 13.07% | 6.67% | 0.11% |
| Ackbar, frame 1580 | 12.81% | 6.12% | 3.95% | 23.04% | 16.48% | 5.56% | 0.02% |
| Hangar, frame 1690 | 5.18% | 7.37% | 1.88% | 0.30% | 26.94% | 7.61% | 0.03% |
| Launch, frame 1810 | 26.53% | 1.30% | 3.31% | 0.00% | 21.36% | 5.40% | 0.01% |

The hot bridge background uses the generated clipped mirror draw at
`FRONTEND.OVL+17312`, separately from the native sprite routines. The first
Ackbar speech block took 8.72 ms to submit in a separate 030 beam measurement
with `--scene speech --sample-bytes 31197`, interrupts included. The launch has
zero Sound Blaster block submissions in the DOS and Amiga timing traces.

The decoder now keeps the destination origin in an address register, reads
controls directly into the count register and carries the clipped width into
the scratch-to-destination copy. The line exit precedes its first write and
the control exit leaves the rejected control for the generated loop. In eight matched
Turkana intervals it used 6.46M → 5.85M cycle units with the same 32 calls, 40
EMS refills and 15,744 visible pixels written. At the laser anchor the decoder
used 15.46M → 15.41M cycle units with 64 calls, 72 refills and 155,710 visible
pixels. The 1401–1408 TIE window had 48 decoder and 37 unclipped draw calls
in both builds. Its copy made 16 marks and its C2P converted 512,000 pixels
in both. All sampled sprite calls returned through their native paths.

| Shot | DOS (s) | 040 `dc63394` → optimized (s) | 040 median before → after (ms) |
|---|---:|---:|---:|
| Turkana patrol | 29.95 | 36.40 → 35.96 | 120 → 120 |
| TIE attack | 26.58 | 34.82 → 34.38 | 120 → 120 |
| Ackbar | 7.75 | 15.48 → 15.34 | 200 → 200 |
| Hangar prep | 10.23 | 13.10 → 13.26 | 140 → 140 |
| X-Wing launch | 7.18 | 14.74 → 14.12 | 100 → 100 |

MEASURED, one instrumented 040 run per arm. The full intro took 455.78 →
453.68 s. Both matched all 7,608 DOS copy returns and their six screen and
palette checkpoints matched byte for byte. The hangar's sampled eight frames
included width-219 fallbacks in the optimized run and full-width copies in
the baseline, so compare its complete shot and report the sample counts
without treating them as equal drawing work.
The 030 profiling runs also matched the DOS copy stream. Their hangar
checkpoint differed by 93 pixels, the same two variants seen in the step 2
controls. The optimized 030 checkpoint matched both 040 arms.

Across the launch, the ready interval was 105.53 → 101.05 ms, against about
51 ms per DOS frame. The matched conversions averaged 24.54 → 23.61 ms and
started 0.65 → 0.44 ms after ready. A queued frame was shown on the next PAL
field in both runs. Of the 140 consecutive handoff intervals, 46 → 45 took two
or three fields. There were 78 → 70 additional conversions at an already
converted copy ordinal. A copy ordinal can also cover writes outside the
screen-copy library. In the sampled 030 launch intervals, all three baseline
VGA whole-frame fallbacks came from the music interrupt restoring DS at
`ADLIB_W.IMS+00A4E`. The same restore accounted for nine fallbacks in Ackbar
and ten in the hangar, where the BIOS-chain return at +00A3B added three.

The DOS sprite oracle passed 160 runs and caught all 19 plants. The compute
contract, code-write and IRQ-row controls and their plants passed. Both
images used identical generated poll sets. The production 040 image started 45
Sound Blaster blocks by `m02i` and completed 32 by the speech test's last probe.

### Intro scene cuts

Record the same guest-PC brackets on the pinned `FASTYES.CFG` DOS run and the
PAL 040. Use a fresh image and output directory for each build. The 030
instruction-profile image marks the same cuts and fits the preset's Fast RAM.

```sh
nice -n 10 python3 tools/intro_cuts.py record INTRO_CUTS
nice -n 10 python3 tools/perf_film.py tmp/cuts-040 --scene intro-full --cpu 68040 \
    --intro-image tmp/cuts-040-image --intro-cuts ref/dosbox/runs/INTRO_CUTS/trace
nice -n 10 python3 tools/intro_cuts.py report ref/dosbox/runs/INTRO_CUTS/trace tmp/cuts-040
nice -n 10 python3 tools/perf_film.py tmp/cuts-030 --scene intro-full --cpu 68030 --mmu-off \
    --intro-profile --intro-image tmp/cuts-030-image --intro-cuts ref/dosbox/runs/INTRO_CUTS/trace
```

The cut runs from the last old copy return to the first new copy return. Both
arms must reach `m02i` and match the 7,608-copy stream. The report gives the
file service and EMS brackets, the resource reader, the PIT-paced wait,
the palette step and its nested retrace and DAC spans, and the time outside
the union of those brackets. The 040 report also gives I/O-window fields
and the first handoff at or beyond the last copy of the new frame, with
its conversion and queue-to-show times.
The I/O fields overlap the DOS file service spans. Inconsistent beam brackets
are counted and excluded from the phase subtotals. The 030 profiles start at
the last copy before each cut and cover 100 fields each.

The 040 baseline spent 1.03–1.39 s between the first open and last close of
the Imperial bridge, wide hangar, Ackbar and hangar prep cuts, against
0.095–0.135 s on DOS. The window includes the translated loader and scene setup.
The file-read brackets accounted for 0.16–0.23 s, and the EMS-map brackets for
0.014–0.069 s. The logo's open-to-close
window was 1.73 s against 0.15 s. The credits' corresponding window was 0.31 s
against 0.04 s. MEASURED on one normal-speed `a1200-040` run of `7b27dd1`.

DOS and the 040 each executed 32 retrace waits and DAC updates in five cuts
and 16 in the logo cut. The median interval was 14.3 ms on DOS and 40.1 ms on
the 040. The 040 often spent enough time generating and writing the next
palette to miss one 20 ms retrace. The converted pixels for the first new
frame were handed off 40–100 ms after its last copy. That interval includes
20 ms from queue to show. The table's cut times end at the earlier first
new copy and are independent of that handoff.

`FRONTEND.OVL+11AFE` reads chunks of up to 64 bytes through the original DOS
file library. Its byte copy at +11B51..+11B72 has the same instructions and
stack layout as FLIGHT's copy at +188A2..+188C3. Both now use `chunk_copy`,
which checks the stack-frame and destination bounds and the music driver's
memory, then copies in longs with one EMS guard per chunk where needed. The
native resumes at +11B75 with the original loop's writes, registers and flags.

In the baseline's 100-field 030 cut profiles, the resource reader's self cost
was 15.34% for Imperial bridge, 2.25% for the wide hangar, 6.90% for Ackbar,
14.04% for hangar prep, 33.89% for the X-Wing logo and 5.45% for the credits
(MEASURED). The wide hangar window includes its fade and the beginning of
the load. In the Imperial bridge profile the fade interpolation at
`FRONTEND.OVL+06BFE` took 13.68% with callees, including 13,057 calls to the
32-bit divide at `XWING.EXE+0373E` across the window. The credits window
spent 21.67% in the two resource slot lookups at `FRONTEND.OVL+138CA` and
`+139EC` by self cost. These profiles use the cycle-exact 030 for attribution.

```sh
nice -n 10 python3 tools/pc_run.py native-chunk-intro-m02i-intro-played \
    --fastyes --services --time-limit 600 \
    --snapshots 'entry0@FRONTEND.OVL+11b51#1,entry1@FRONTEND.OVL+11b51#32,entry2@FRONTEND.OVL+11b51#2000,entry3@FRONTEND.OVL+11b51#6000' \
    --exit-after entry3
nice -n 10 make t-chunk-copy t-sab-chunk-copy
```

MEASURED on `a1200-040`, one baseline and two runs after the change. The last
run also brackets the resource reader and the PIT-paced wait at
`FRONTEND.OVL+0BA98`. All six cuts matched DOS copy ordinals and file-read,
EMS-map and DAC-update counts. The last column is DERIVED by subtracting
20 ms per recorded OS I/O field. Each 040 cell gives the baseline, the first
run after the change and the repeat, in that order.

| Cut | DOS (s) | 040 elapsed (s) | 040 OS I/O (s) | 040 outside OS I/O (s) |
|---|---:|---:|---:|---:|
| Imperial bridge | 0.78 | 3.00 / 3.12 / 2.76 | 0.00 / 0.40 / 0.18 | 3.00 / 2.72 / 2.58 |
| Wide hangar | 0.81 | 3.31 / 3.61 / 3.02 | 0.12 / 0.98 / 0.28 | 3.19 / 2.63 / 2.74 |
| Ackbar | 0.83 | 3.38 / 4.09 / 3.07 | 0.08 / 1.08 / 0.16 | 3.30 / 3.01 / 2.91 |
| Hangar prep | 0.79 | 3.12 / 4.06 / 2.90 | 0.14 / 1.40 / 0.32 | 2.98 / 2.66 / 2.58 |
| X-Wing logo | 0.51 | 2.83 / 2.93 / 2.29 | 0.10 / 0.80 / 0.10 | 2.73 / 2.13 / 2.19 |
| Rolling credits | 0.76 | 2.48 / 2.70 / 2.45 | 0.02 / 0.36 / 0.06 | 2.46 / 2.34 / 2.39 |

The extended DOS and 040 traces reached the same reader and wait calls.
Reader times include their file reads and EMS calls. MEASURED in ms.

| Cut | Reader DOS → 040 (ms) | PIT-paced wait DOS → 040 (ms) |
|---|---:|---:|
| Imperial bridge | 93 → 772 | 183 → 29 |
| Wide hangar | 99 → 621 | 190 → 30 |
| Ackbar | 84 → 519 | 189 → 69 |
| Hangar prep | 64 → 413 | 184 → 0.3 |
| X-Wing logo | 117 → 751 | 97 → 25 |
| Rolling credits | 28 → 187 | 190 → 70 |

The full intro took 454.12 / 458.92 / 450.18 s. The OS I/O windows over the
copy stream took 2.06 / 10.94 / 3.68 s. The six screen and palette checkpoints
were byte-identical across the 040 runs. All paired the 43 DOS Sound Blaster
payloads in order and had one additional request. Through DOS frame 1685,
picture-relative request offsets moved by at most 40 ms in the first comparison
and 20 ms in the repeat. The cue at frame 1979 moved 780 ms later relative
to the picture in the first run and 280 ms earlier in the repeat.

`test-amiga-fade` checked five fades to black, and Sound Blaster host lockstep
passed at `m01-logo` with the new poll set. `test-amiga-speech` started 45
blocks by `m02i` and had 32 completions by its final probe. The chunk-copy
oracle passed 198 cases and caught all 26 plants. The compute contract,
code-write and IRQ-row checks and their plants passed.

### Wide hangar DAC and loader follow-up

`FRONTEND.OVL+17908..+17910` polls `3DAh` until bit 3 clears and sets again.
The upload at `+17917..+17927` issues one DAC index write per upload and three
component writes per colour. These writes update a shadow DAC. The display task
patches the inactive Copper list and queues it for the next vertical blank.
The step 5 `XWing::setPalette` also converted dirty rows of the inactive bitmap.
`XWing::beginIO` flushes the display
and can wait up to three fields for its queued list before starting the OS I/O
field counter.

Test Drive 3 `b624ac4` bypasses a `3DAh` wait at its frame-copy site in production
and lets the Copper publish at vertical blank. Its palette fade still uses the
VGA status model from `6388407`. X-Wing uses the retrace wait once per fade step,
so a bypass can change which intermediate palettes reach the display. Ultima
Underworld `c7f02fd` provides a separate example of coalescing a palette change
with its picture through `plat_palette_next`.

MEASURED on the complete wide-hangar repeat. DAC uploads started every 40.064 ms
at the median, against 14.268 ms on DOS. The next retrace poll started a median
of 28.667 ms after the previous upload started, past the next 20 ms VGA-status
edge. The retrace brackets total 349 ms on the 040 and 352 ms on DOS. The guest
can miss a field while preparing and uploading the palette even though the time
inside the retrace loop is similar. In the 439 ms of DAC brackets, two full-screen
conversions account for 71 ms.

The 1,248 ms outside the 040 cut brackets divides along the copy-to-copy
timeline as follows. Durations subtract the union of the instrumented routines
inside each interval. Of the remaining time, 157 ms overlaps C2P and 1,091 ms
still includes unpriced guest, interrupt and OS work.

| Interval | DOS outside brackets (ms) | 040 outside brackets (ms) | 040 C2P within that time (ms) |
|---|---:|---:|---:|
| Last copy to first palette step | 6 | 110 | 47 |
| First palette step to first open | 48 | 488 | 37 |
| First open to last close | 30 | 290 | 0 |
| Last close to end of final palette step | 39 | 224 | 0 |
| End of final palette step to first new copy | 9 | 136 | 73 |

The retained 100-field 030 profile covers the fade-out and the start of the
load, with the generated chunk copy. `tools/profile_tree.py` finds 13.88% in the
palette interpolation dispatcher `+06BFE` including its two paths `+06DF2` and
`+06F46`. Their caller `+10BA4` runs the interpolation separately from the
`+067EA` apply bracket. The per-component helpers run 13,056 signed multiplies
and 13,056 divisions by 256 across the window. Including one additional
divide, their self time was 7.57%. The same window contains 16 DAC index writes
and 4,080 writes of each RGB component. The FM loop renderer's self time is
18.92% in this profile, so elapsed video brackets can include audio service.
This is 030 attribution.

The extended cut observer brackets the DOS loader's `fread` and clock/input
calls around each chunk, the resource slot table and flags, scene setup, palette
interpolation, and the four platform I/O phases. Reader and slot probes record
only the wide-hangar cut on the Amiga. The DOS report uses the same scopes.

| Wide-hangar phase (ms) | DOS | PAL 040 |
|---|---:|---:|
| Interpolation, including the mappers | 66.2 | 468.1 |
| `fread` outside DOS file and EMS services | 13.5 | 99.8 |
| Clock and input | 13.6 | 252.5 |
| Resource slot table and flags | 8.7 | 228.3 |
| Scene setup call | 9.4 | 193.1 |
| Display drain before `beginIO` hands back control | | 54.7 |
| Handback and takeover | | 7.5 |
| OS window, including raw file calls | | 127.4 |
| Raw file calls in those windows | | 113.3 |
| Outside the union of the brackets | 55.4 | 515.6 |
| Copy to copy | 813.8 | 3,101.4 |

MEASURED, one matched `FASTYES.CFG` run per arm, with the step 5 renderer.
The coarse OS field counter reported 140 ms in the cut. The platform brackets
measure partial OS fields. Nested brackets overlap, and the report excludes
inconsistent beam stamps. Of 3,130 `fread` pairs, 13 were excluded on the 040.
The buffered-hit path at `XWING.EXE+01AFD` calls the C runtime's
`REP MOVSW` and byte tail at `+0345E`. The translated forward path already
copies non-overlapping spans with unrolled 68k longword moves. The 99.8 ms
bracket measures all `fread` work outside DOS and EMS services, including
buffer bookkeeping and refills. The separately measured clock and input
calls stay in the reader.

The original's 25 opens include 14 for `HANGER1.LFD`. All 393 bracketed reads
take 512 bytes, for 201,216 bytes total. Each file, offset and length tuple is
unique within the cut. The read-ahead replay at 8 KiB uses 44 refills, 23 seeks
and 50 opens and closes. At 16 KiB it uses 32 refills with the same seeks and
opens and closes. `HANGER1.LFD` alone accounts for 70 of the 117 predicted
handbacks at 8 KiB. These are DERIVED service counts. The 040 repeat spent
280 ms in complete OS I/O fields, and the pre-handoff display wait is outside
that counter.

The isolated interpolation kernel uses a signed multiply and adds 255 before
the arithmetic shift on negative products. On the host 68020, the 256-colour
cases at `+06E51` and `+06FA5` used 7,410 and 8,178 instructions from ready
pointers, against 158,699 and 162,843 in the generated guest loops. The two
paths' 1-, 8-, 64- and 256-colour results matched the original x86 output
bytes. These are instruction counts for the kernels. Production entry guards,
guest state restoration and emulated fade timing still need verification.

The palette-only handoff reuses the last completed bitmap. The ready picture and
its palette share one list. The DOS read path copies reversed bytes by swapped
longwords, adapted from Wing Commander 2 `615b6f3`. In two matched 040 runs the
wide-hangar DAC brackets contained 72.2 and 72.9 ms of C2P on the baseline and
zero after those changes. DOS read spans went from 235.4 and 257.3 ms to 160.8
and 193.4 ms. The `fread` work outside DOS and EMS stayed near 100 ms.

The `HANGER1.LFD` cache fills in the first open and gives subsequent read-only
handles their own position over the same bytes. The wide-hangar cut used 76 OS
windows in each cache run, down from 173. The raw file brackets, including the
initial fill, went from 125.7 and 149.5 ms to 59.1 and 109.1 ms. The handoff
timings vary with the field and OS scheduling. The whole-intro ranges overlapped
with and without the archive cache.

| Matched timing (s) | DOS | PAL 040 step 5 | PAL 040 palette and reads | PAL 040 with archive cache | PAL 030 with archive cache |
|---|---:|---:|---:|---:|---:|
| Full intro | 361.447 | 410.100 / 411.420 | 407.240 / 408.660 | 407.340 / 408.560 | 370.020 |
| Wide-hangar cut | 0.814 | 3.101 / 3.183 | 3.023 / 3.044 | 2.846 / 2.882 | 1.700 |
| Turkana patrol | 29.950 | 35.980 / 36.020 | 35.920 / 36.040 | 36.020 / 36.040 | 30.040 |
| TIE attack | 26.580 | 34.720 / 34.340 | 34.480 / 34.580 | 34.780 / 34.820 | 26.440 |
| Ackbar | 7.751 | 12.000 / 12.020 | 12.020 / 12.000 | 11.980 / 11.920 | 7.740 |
| Hangar prep | 10.230 | 10.280 / 10.320 | 10.260 / 10.280 | 10.240 / 10.260 | 10.160 |
| X-Wing launch | 7.175 | 10.420 / 10.500 | 10.200 / 10.440 | 10.520 / 10.460 | 7.120 |
| Rolling credits | 121.361 | 120.640 / 120.660 | 120.720 / 120.680 | 120.700 / 120.740 | 120.780 |

MEASURED with the same cut probes in each 040 arm. The 030 uses the full intro
observer without the cut buffers so it fits in 8 MiB. Every arm matched the
order of all 7,608 DOS copies and kept the six VRAM and DAC samples identical
to the baseline. The 030 matched all 43 digital audio payloads. Each 040 matched those
43 in order and made one extra request at the first dogfight cut. The zoom and
crawl both kept 100 ms median and 120 ms p95 copy cadence.

At the last matched digital audio cue (DOS frame 2120) the step 5 image was 117 and
97 ms later relative to the picture than DOS. The palette and reversed-read
image was 57 and 77 ms later. With the archive cache the offsets were 117 and
77 ms on the 040 and 17 ms on the 030. On the 040 the cue at the Ackbar exit
(DOS frame 1631) still led DOS by 673–693 ms. The cue before the last dogfight
(DOS frame 2075) was 1,084 ms late on the baseline and 964 ms late in both
archive-cache runs.

The DAC batch handles a conventional-memory source, a non-wrapping source
span and an in-range palette interval. It uploads through the shadow DAC and
leaves the last RGB trip to the translated loop. The host and deterministic
Amiga replay still execute the original port sequence, with the same poll set.
`tests/test_dac_batch.py` checks the shadow, cursor and guest registers against
the x86 uploader, including the first and last palette entries, a source
ending at FFFFh and the translated fallbacks. Its source-offset plant fails the
byte comparison.

The 040 ordinary-wait control, batch trial and wait-bypass-only trial all
matched the 32 original DAC upload returns byte for byte. The table measures
each fade from its first completed upload to its last. Counts of ordered
shown steps use exact palette-byte matches, including steps shown after a
missed one.

| Wide-hangar DAC trial | DOS | Ordinary | Batch, with wait | Bypass only |
|---|---:|---:|---:|---:|
| Full intro (s) | 361.447 | 409.560 | 402.880 / 404.960 | 405.720 |
| Cut, copy to copy (ms) | 814 | 2,929 | 2,660 / 2,681 | 2,323 |
| Time inside DAC uploads (ms) | 20.2 | 283.9 | 11.7 / 11.9 | 190.5 |
| Fade out (ms) | 214 | 679 | 521 / 381 | 356 |
| Fade in (ms) | 214 | 599 | 381 / 381 | 356 |
| DOS steps shown in order | | 18 / 32 | 18 / 32 in both | 18 / 32 |
| Distinct shown palettes outside the DOS steps | | 16 | 0 in both | 5 |

MEASURED with the same cache, palette-only handoff and cut observer in the
Amiga arms. The bypass follows Test Drive 3's conditional hook, here at
`FRONTEND.OVL+17905..+17910`. It leaves DX at 3DAh and AL at 09h before the
translated upload, and otherwise keeps the original code for replay or when
TF is set. The production path keeps the wait. The batch removes the mixed
palettes measured in the control without shortening both fades to the
bypass's cadence.

The final pair of PAL presets used one image with the full intro observer and
no cut probes. Each preset ran once with and once without the batch. Times
are from the first LucasArts copy to `m02i-intro-played`. The wide-hangar cut
in this comparison uses copy returns rounded to PAL fields.

| Full intro timing (s) | DOS | PAL 040 before batch | PAL 040 with batch | PAL 030 before batch | PAL 030 with batch |
|---|---:|---:|---:|---:|---:|
| Full intro | 361.447 | 407.100 | 401.740 | 372.560 | 370.880 |
| Wide-hangar cut | 0.814 | 2.620 | 2.340 | 1.720 | 1.660 |
| Turkana patrol | 29.950 | 35.980 | 35.900 | 30.000 | 30.080 |
| TIE attack | 26.580 | 34.520 | 34.740 | 26.460 | 26.460 |
| Ackbar | 7.751 | 11.920 | 11.940 | 7.740 | 7.720 |
| Hangar prep | 10.230 | 10.240 | 10.260 | 10.180 | 10.180 |
| X-Wing launch | 7.175 | 10.360 | 10.560 | 7.120 | 7.120 |
| Rolling credits | 121.361 | 120.680 | 120.700 | 120.720 | 120.840 |

The batch left a 40.293 s gap to DOS on the 040 and 9.433 s on the 030.
On the 040, 22.043 s accumulated within shots, 18.140 s between shots, and
0.109 s after the last copy. The TIE attack, Turkana patrol, Ackbar, and
X-Wing launch accounted for 21.68 s within shots. On the 030, the shots
together took 0.877 s less than DOS and the transitions added 10.200 s.
The largest remaining 040 transition gaps were into Ackbar (1.79 s), the
first dogfight (1.65 s), hangar prep (1.61 s), the wide hangar (1.53 s),
and the X-Wing logo (1.45 s). The wide-hangar shot itself added 0.05 s.

All four runs matched the order of 7,608 copies. The six screen and DAC
samples were byte-identical, and the zoom and crawl kept 100 ms median and
120 ms p95 cadence. Each final arm started exactly the 43 DOS digital audio
payloads in order. The 040 comparison arm without the batch made one extra
request at the first dogfight. The final 040 speech smoke reached `m02i`
with 44 blocks started, including the one-byte test, and counted 31
completions at its last probe. The live fade check passed all six fades
and caught five failures on its plant.

Picture-relative offsets against DOS changed as follows through the last
spoken cue. Positive is later relative to the matched picture.

| DOS frame | PAL 040 before → with batch (ms) | PAL 030 before → with batch (ms) |
|---|---:|---:|
| 1603 | −364 → −324 | 16 → 36 |
| 1631 | −653 → −673 | 27 → 27 |
| 1930 | 975 → 675 | 455 → 375 |
| 1979 | 806 → 1,426 | 906 → 546 |
| 2075 | 864 → 964 | 804 → 624 |
| 2120 (last digital audio cue) | 57 → 117 | 17 → 17 |

```sh
run=ref/dosbox/runs/INTRO_CUTS
nice -n 10 python3 tools/intro_cuts.py report "$run/trace" tmp/cuts-040
nice -n 10 python3 tools/intro_cuts.py files "$run/trace" 1446
nice -n 10 python3 tools/intro_cuts.py files "$run/trace" 1446 --events | gzip > tmp/hangar-files.csv.gz
nice -n 10 python3 tools/intro_cuts.py dac-record "$run/trace" HANGAR_DAC
nice -n 10 python3 tools/intro_cuts.py dac-report ref/dosbox/runs/HANGAR_DAC/trace tmp/cuts-040
nice -n 10 python3 tools/intro_palette_price.py ref/dosbox/runs/HANGAR_DAC/trace/snap-dac-1
nice -n 10 python3 tests/test_dac_batch.py ref/dosbox/runs/HANGAR_DAC/trace/snap-dac-1 \
    tmp/cuts-040-image/out/XWing.elf --sabotage
nice -n 10 python3 tools/file_buffer_sweep.py tmp/hangar-files.csv.gz "$run/c/XWING" --sizes 8,16,32
nice -n 10 python3 tools/profile_tree.py tmp/cuts-030-image/out/XWing.elf tmp/cuts-030/profile-2.bin \
    --gen tmp/cuts-030-image/gen --frame FE_0E602
nice -n 10 python3 tools/profile_report.py tmp/cuts-030/profile-2.bin tmp/cuts-030-image/out/XWing.elf \
    --entries tmp/cuts-030-image/gen --count FE_17917 --count FE_1791B --count FE_1791F --count FE_17923
```

### Four slow intro shots

The final DAC batch build at `bc5f8f4` adds 21.68 s across these four shots on
the PAL 040 preset. The PAL 030 remains within 0.13 s of DOS in each shot.
The table compares DOS intervals with the same final image on both named PAL
presets with display phases enabled (MEASURED, one run per arm). The C2P
bracket includes the dirty-row scan, conversion and row bookkeeping. Full
screens count all picture conversions inside each shot, including intermediate
conversions at the same copy ordinal.

| Shot | DOS mean (ms) | Ready interval, 040 / 030 (ms) | Copy, 040 / 030 (ms/frame) | C2P, 040 / 030 (ms/matched frame) | Full screens / picture conversions |
|---|---:|---:|---:|---:|---:|
| Turkana patrol | 102.22 | 122.71 / 102.74 | 14.22 / 3.88 | 37.29 / 11.51 | 213 / 296 |
| TIE attack | 102.23 | 133.71 / 101.90 | 11.89 / 3.38 | 39.50 / 11.73 | 263 / 264 |
| Ackbar | 101.98 | 157.57 / 101.92 | 9.40 / 3.01 | 31.96 / 9.95 | 5 / 81 |
| X-Wing launch | 51.25 | 75.71 / 50.92 | 2.81 / 1.00 | 14.63 / 4.44 | 3 / 144 |

The 040 C2P bracket is 3.2–3.4 times the 030's. Both converted the same pixel
area except in Ackbar, where the 040 converted 320 extra pixels out of 4.50M.
Every matched ready frame was shown. Conversion started within 1 ms of ready
on average and every queued frame in these four shots was shown on the next
PAL field. Three to four picture conversions per shot repeated a copy ordinal.
Both phase runs reached `m02i` and matched all 7,608 DOS copy sites and all 43
DOS PCM payloads. Their six screen and DAC samples matched the original 040
timing run byte for byte. The checkpoint in each of the four shots also
matched DOS. The 040 requested one extra 7,853-byte block in the first dogfight,
outside the measured shots. Two earlier PAL 040 phase runs with the cut
observer recorded the same conversion counts and pixel areas in all four shots.

The four shots held 260, 0, 0 and 0 ms respectively in the Amiga I/O window,
as measured by the difference of its cumulative field counts at the shot's
first and last matched copies. Turkana's I/O falls entirely in the interval
ending at frame 981 (520 ms on the 040 and 110 ms on DOS).

The production 040 accumulates 5.29 s of its 5.95 s Turkana gap after frame
880 and 6.20 s of its 8.16 s TIE gap after frame 1315 (DERIVED by subtracting
the matching DOS copy intervals). The three intervals ending at TIE frames
1428–1430 add 0.80 s. Its last digital block request is at frame 1407 in
both traces. In launch, the interval ending at frame 1802 is 380 ms
against 51 ms on DOS. Even after dropping each shot's six largest excess
intervals, its gap is 5.20, 6.89, 3.54 and 2.65 s respectively. The shot
durations capture a sustained cost alongside the slowest frames.

The PAL 040 shot-work run puts the clipped decoder at 39–42 ms per frame in
Turkana and TIE attack and 25 ms in launch. In Ackbar the bridge background
takes 33 ms, alongside 40 ms across the two sprite paths. The large C2P cost
recurs in all four shots. The DOS pacing routine occupies 83–85 ms of its
102 ms frames in three shots and 42 ms of the 51 ms launch frame. On the 040
it occupies at most 6.5 ms and accounted for no measured picture conversions
inside its bracket. The 040 reaches the pacing routine with most or all of
the budget spent (DERIVED).

| Shot | PIT routine, DOS / 040 | Clipped decode | Unclipped draw | Bridge background | Copy | C2P | Outside the brackets |
|---|---:|---:|---:|---:|---:|---:|---:|
| Turkana patrol | 84.78 / 4.46 | 39.15 | 0.71 | 0.00 | 14.24 | 37.03 | 27.18 |
| TIE attack | 85.19 / 0.34 | 41.62 | 3.30 | 0.00 | 11.77 | 39.11 | 36.36 |
| Ackbar | 82.78 / 0.08 | 27.07 | 13.39 | 32.99 | 9.41 | 32.78 | 42.43 |
| X-Wing launch | 41.94 / 6.46 | 24.52 | 1.07 | 0.00 | 2.74 | 14.79 | 26.25 |

MEASURED in ms per matched copy interval, one run per arm. The probe image
reached `m02i` with the full copy stream and all six baseline screen and DAC
samples. It matched the 43 DOS payloads and repeated the extra first-dogfight
request seen in the display-phase arm. Its four shot durations differed from the
production timing by 0.02, −0.34, 0.06 and 0.04 s in table order. The report
discarded four inconsistent beam pairs in Ackbar and two in launch, all in
the sprite brackets. Outside-bracket time includes other guest work, audio,
I/O and diagnostic overhead.

The final image's 100-field instruction profiles use the 030 MMU-off core.
Shares are inclusive and local to the four sampling windows (MEASURED,
`tools/profile_tree.py --frame FE_0E602`). The exact 040 MMU preset produces
empty FS-UAE instruction traces. Measure its elapsed phases with the beam
probes. The MMU-off profile run took 405.94 s and matched all 7,608 DOS copy
sites and the six screen and DAC samples from the 040 timing run. The normal
030 timing comparison uses the named preset with its MMU. The call tree
separates the two sprite natives from the generated bridge background and
identifies the shared palette copy and compare loops
(`+06104` and `+062B6`), which operate on RGB triples.

| After DOS frame | Sprite decode | Unclipped sprite draw | Bridge background `+17312` | `+06104` and `+062B6` | C2P |
|---|---:|---:|---:|---:|---:|
| Turkana 800 | 16.21% | 0.00% | 0.00% | 12.60% | 16.49% |
| TIE attack 1400 | 25.86% | 8.23% | 0.00% | 10.70% | 13.85% |
| Ackbar 1580 | 14.58% | 6.63% | 25.27% | 7.52% | 7.95% |
| Launch 1810 | 28.92% | 1.40% | 0.00% | 16.16% | 11.02% |

The two sprite paths and C2P are common targets. The bridge background is
Ackbar's largest sampled routine. The launch still has the tightest DOS
frame budget and has zero guest Sound Blaster submissions. The four local
`sb_field` self shares are at most 0.06%. The TIE profile includes a sample
request whose diagnostic payload hash alone used 1.40% of that window.
In the next eight matched TIE frames after 1400, the clipped decoder wrote
165,224 scratch bytes and 119,085 visible bytes over 48 calls. In launch
frames 1811–1818 it wrote 185,513 scratch bytes and 190,875 visible bytes
over 27 calls. All those calls completed natively (MEASURED,
`tools/intro_copy_census.py --animation`).

Use the full DOS timing trace for the ready and copy reports and the DOS cut
trace from `tools/intro_cuts.py record` for the PIT brackets. The work observer
uses the first copy return of each shot's first and last DOS frames as its
boundaries. It brackets the two call sites each for the clipped decoder and
unclipped draw, the bridge background's call at `+0F0E7..+0F0EC`, and pacing
at `+0BA98..+0BAC3`. It reuses the beam stamps for compare-and-copy and
conversion. The elapsed brackets include interrupt work that runs inside
them. The report uses their union for the time outside those brackets.

```sh
nice -n 10 python3 tools/perf_film.py tmp/intro-shot-040 --scene intro-full --cpu 68040 \
    --intro-shot-work ref/dosbox/runs/INTRO_CUTS/trace
nice -n 10 python3 tools/intro_cuts.py shot-work ref/dosbox/runs/INTRO_CUTS/trace tmp/intro-shot-040
nice -n 10 python3 tools/intro_display_phases.py ref/dosbox/runs/INTRO_RUN/trace tmp/intro-040-phases tmp/intro-030-phases
nice -n 10 python3 tools/profile_tree.py tmp/intro-image/out/XWing.elf tmp/intro-030-profile/profile-2.bin \
    --gen tmp/intro-image/gen --frame FE_0E602
```

#### Short sprite packets

The clipped decode and unclipped draw natives copy one to three bytes inline
when the current source chunk covers the whole copy. They emit one- to
three-byte repeats inline once the value has been read through the EMS guard.
Longer packets and copies split by a boundary use the existing helpers. The
clipped decoder keeps the scratch image, including on its original exits.

MEASURED on the PAL `a1200-040`, one `--intro-shot-work` run per arm. The
copy ordinals and sprite call counts match, with up to one rejected beam pair
per sprite routine and shot. The conversion areas agree except for one
54,720-pixel intermediate conversion that the candidate skipped in Ackbar.
The two sprite columns sum each shot's complete call brackets.

| Shot | Clipped decode (s) | Unclipped draw (s) | First-to-last matched frame (s) |
|---|---:|---:|---:|
| Turkana patrol | 11.419 → 9.979 | 0.205 → 0.175 | 35.94 → 34.58 |
| TIE attack | 10.646 → 9.343 | 0.798 → 0.772 | 34.50 → 33.38 |
| Ackbar | 2.069 → 1.841 | 1.015 → 0.877 | 11.96 → 11.56 |
| X-Wing launch | 3.766 → 3.195 | 0.129 → 0.112 | 10.62 → 10.30 |

The full intro took 401.02 → 397.18 s. Both arms reached `m02i` with all
7,608 DOS copy sites and six byte-identical Amiga screen and DAC checkpoints.
TIE attack's median stayed at 120 ms and its p95 moved from 180 to 200 ms
in this pair. The earlier 040 shot-work baseline also had a 200 ms p95.
They submitted the 43 DOS PCM payloads in order and the same extra request
in the first dogfight. At Ackbar's DOS frame 1631 the cue was 673 → 573 ms
early. At dogfight frame 1979 the cue was 806 → 906 ms late. The last
spoken cue was 77 → 57 ms late.

The matched normal 030 display-phase run took 370.94 → 370.18 s for the full
intro. In table order the shots took 30.04 → 29.98, 26.46 → 26.42,
7.74 → 7.72 and 7.12 → 7.14 s on that preset. It matched all DOS copy sites,
all 43 PCM payloads and the six control screen and DAC samples.

The 040 census counts drawn plain and coded rows, literal and repeat packet
lengths, visible and scratch writes, and source chunk refills, including those
that call the EMS guard. It collects counts between the matched DOS copies
with a diagnostic build. Use a separate image to time the work with the beam
brackets. Compare the clipped decode and unclipped draw independently.

| DOS frames | Native | Plain / coded rows | Literal / repeat packets | EMS refills | Scratch / visible bytes |
|---|---|---:|---:|---:|---:|
| 881–1027 | Clipped | 266,053 / 28,775 | 519,446 / 789,990 | 1,659 | 4,561,128 / 4,717,416 |
| | Unclipped | 2,187 / 2,420 | 21,368 / 34,035 | 90 | 0 / 240,748 |
| 1361–1368 | Clipped | 13,716 / 1,160 | 18,078 / 37,327 | 72 | 234,207 / 152,067 |
| | Unclipped | 197 / 484 | 1,744 / 2,724 | 31 | 0 / 21,435 |
| 1401–1408 | Clipped | 13,705 / 648 | 11,984 / 25,656 | 48 | 165,224 / 119,130 |
| | Unclipped | 199 / 1,088 | 8,642 / 15,608 | 53 | 0 / 97,591 |
| 1428–1444 | Clipped | 29,185 / 2,302 | 30,355 / 65,858 | 133 | 426,673 / 318,776 |
| | Unclipped | 1,169 / 1,694 | 14,311 / 22,793 | 128 | 0 / 148,042 |
| 1802–1811 | Clipped | 2,226 / 960 | 15,850 / 38,340 | 50 | 226,440 / 229,980 |
| | Unclipped | 580 / 129 | 801 / 1,320 | 31 | 0 / 12,227 |

Across these windows 68% of clipped literals and 71% of clipped repeats were
one to three bytes. In the unclipped draw the shares were 75% and 65%.
All source chunk refills in these windows went through the EMS guard.

```sh
trace=ref/dosbox/runs/INTRO_RUN/trace
nice -n 10 python3 tools/perf_film.py tmp/intro-sprites --scene intro-full --cpu 68040 \
    --intro-sprite-census "$trace"
nice -n 10 python3 tools/intro_sprite_census.py "$trace" tmp/intro-sprites
```

The direct-emission experiment admitted a row when a single repeat of
8–127 pixels described the whole coded row, both source bytes were in the
current chunk and the normal scratch and destination checks passed. It read
the value once and filled the scratch row and the visible span. In the 68k
harness, calls drawing a single complete 8-, 32- or 127-pixel row took 347,
371 or 477 instructions. Direct emission took 349, 373 or 479. Clipping the
127-pixel row to one pixel saved ten instructions (414 → 404), and clipping
it to 61 pixels added two (445 → 447). The mixed
320-pixel row took four extra instructions before using the regular decode
path (3,729 → 3,733). Both arms matched the original x86 in each case.
Only 70 of 33,845 clipped coded rows in the census met the experiment's
single-repeat condition. On the 040 the experiment took 396.88 s for the intro
against 397.18 s for the short-packet build. It matched all 7,608 copy sites
and the same screen, DAC and PCM samples. In the TIE shot 238 ms of the
242 ms saved inside the decoder came from two call brackets. The median of
the 1,770 matched per-call differences was +3 µs. The short-packet build
keeps the scratch copy.

For mixed rows, a separate validation walk would read, decode and check each
packet before drawing. The 030 instruction trace for TIE frames 1401–1408
contains 60,240 executed instructions in the 648 scratch-to-visible copies,
including their calls. Even three instructions per packet for a validation
walk would take 112,920 instructions across the same 37,640 packets before
clipping or storing pixels (DERIVED).

The short-packet oracle adds exact one-, two- and three-byte packets in
both paths and literals split by an EMS page. The clipped decoder also
checks a literal whose final byte wraps to offset 0. The clipped and
unclipped oracles passed 168 and 108 cases and caught all 21 and 17 plants.
The compute contract, code-write and IRQ row checks and their plants passed,
and the production Amiga image built. A separate synthetic
`REP MOVSW` starting at source offset `FFFFh` reads the high byte at linear
`DS*16+10000h` in the original oracle. Both the baseline and short-packet
native take it from offset 0. The short-packet check sends that split copy
through the existing helper.

#### Ackbar bridge background

The clipped/mirrored draw at `FRONTEND.OVL+17312` uses two native loops.
`+173B8` expands coded packets into the existing scratch row through a host
source pointer. It uses the EMS guard to get each source chunk and hands a
split or overlong packet back to the translated loop before consuming it.
`+17436` reverses the visible span four pixels at a time after the translated
code has clipped the row and selected its coordinates. It declines wrapped
or aliased spans and destinations outside conventional memory. The scratch
row and its writes remain in the original format, including zero pixels
within a packet. Gaps between spans come from the original row headers.

Record the row oracle with the Sound Blaster machine and its EMS service
history. The copy ordinal anchors the captures within the bridge shot.

```sh
nice -n 10 python3 tools/pc_run.py native-ackbar-bridge --fastyes --services --time-limit 600 \
    --snapshots ackbar@FRONTEND.OVL+e654#1769,draw0@FRONTEND.OVL+17312#3,copy0@FRONTEND.OVL+17436,unpack0@FRONTEND.OVL+173b8#200,draw1@FRONTEND.OVL+17312#7,copy1@FRONTEND.OVL+17436#30,unpack1@FRONTEND.OVL+173b8#320 \
    --exit-after unpack1
nice -n 10 make t-mirror-span t-sab-mirror-span
```

The oracle also drives the original draw through both axis reversals,
clipped edges and gaps, and checks the native handoffs against the original
x86's registers, flags and RAM in both EMS harness modes. It passed 96
comparisons and caught all six sabotage plants. The two loop heads leave
the replay poll set under the compute-row contract. Re-record the Sound
Blaster reference with `nice -n 10 python3 tools/reference.py --polls
m02i-intro-played` after regenerating the poll set.

MEASURED in one matched PAL `a1200-040` run per arm, with `79a9b58` as
the baseline. Both arms reached `m02i` with all 7,608 DOS copy sites.
The six screen and DAC samples were byte-identical across the two arms.
Five pixel samples, including Ackbar at frame 1580, and all six DAC samples
matched DOS. Frame 1690 in hangar prep differed from DOS in both arms.
Both submitted all 43 DOS PCM payloads in order and the same extra
request in the first dogfight.

| Ackbar measure | DOS | 040 baseline | 040 native |
|---|---:|---:|---:|
| First-to-last matched frame (s) | 7.751 | 11.560 | 10.240 |
| Median / p95 frame interval (ms) | 103 / 106 | 160 / 180 | 140 / 160 |
| Ready-to-ready mean (ms) | | 152.35 | 134.92 |
| Total of 87 bridge draw brackets (s) | | 2.455 | 1.077 |

The full intro took 397.18 → 394.60 s. These are request offsets against
the same DOS picture anchors. A negative offset is an early request.

| DOS frame | 040 baseline (ms) | 040 native (ms) |
|---|---:|---:|
| 1567 | +54 | +54 |
| 1597 | +55 | +55 |
| 1603 | −324 | −184 |
| 1615 | +56 | +56 |
| 1631 | −573 | −473 |

Use the same DOS cut and timing traces for both arms.

```sh
cuts=ref/dosbox/runs/INTRO_CUTS/trace
trace=ref/dosbox/runs/INTRO_RUN/trace
nice -n 10 python3 tools/perf_film.py tmp/bridge-040-after --scene intro-full --cpu 68040 --intro-shot-work "$cuts"
nice -n 10 python3 tools/intro_cuts.py shot-work "$cuts" tmp/bridge-040-before tmp/bridge-040-after
nice -n 10 python3 tools/intro_display_phases.py "$trace" tmp/bridge-040-before tmp/bridge-040-after
nice -n 10 python3 tools/frame_interval.py --intro --trace "$trace" --amiga tmp/bridge-040-after
```

The focused PAL 040 replay captured a 33-pixel coded row and its mirrored
copy in the production image. Both matched the original x86's RAM, registers
and flags from the same inputs, including the mapped EMS pages. To repeat
it after the timing run, build the production image and use a fresh run
directory.

```sh
nice -n 10 make amiga
. amiga/env.sh
capture="$PWD/tmp/bridge-replay"
mkdir -p "$capture"
sed "s|@OUT@|$capture|g" amiga/intro_bridge.gdb.in > "$capture/fixture.gdb"
(cd amiga && AMIGA_CPU=68040 WARP=1 FSUAE_RUN=../tmp/bridge-replay/run \
    XWING_GAME_DIR=../tmp/bridge-040-after/game nice -n 10 ./debug.sh "" "$capture/fixture.gdb") \
    > "$capture/gdb.log" 2>&1
nice -n 10 python3 tests/test_mirror_span.py --amiga "$capture"
```

#### Palette copy and comparison in the slow shots

The PAL 040 fixture brackets palette copy `+06104` and compare `+062B6`
from entry through return. It also records the draw, conversion, pacing
and file phases between the matched DOS copies. The windows include the
intervals ending at frames 881–1027 in Turkana, 1316–1445 in TIE attack,
and 1802–1811 in launch. The report ranks the excess intervals against
DOS and keeps the watched frames for comparisons even if their rank moves.

The native rows at `+0616D` and `+06342` keep the palette locks and
resource setup in translated code. Each checks the colour bounds once,
then advances through the RGB bytes with host pointers. The copy uses
32-bit moves on non-overlapping ranges and leaves the original direction's
indexes and flags. The comparison advances through the first unequal
triple. Clipping, wrapped offsets, and EMS addresses take the translated
paths. The copy also falls back for overlapping payloads.

MEASURED in one matched PAL `a1200-040` run per arm, with `0160a16` as
the baseline. Palette call counts matched in all three windows. The totals
include setup, resource locks and releases.

| DOS frame intervals ending at | Palette copy, before → native (ms) | Palette compare, before → native (ms) | Window, before → native (s) |
|---|---:|---:|---:|
| Turkana 881–1027 | 1,050.4 → 42.5 | 475.9 → 29.7 | 19.286 → 18.032 |
| TIE attack 1316–1445 | 1,004.1 → 33.6 | 493.0 → 26.2 | 18.331 → 16.557 |
| Launch 1802–1811 | 197.7 → 2.6 | 34.7 → 2.0 | 1.333 → 1.109 |

The full intro took 395.26 → 391.20 s. The first-to-last frame times for
Turkana, TIE attack and launch were 34.62 → 33.10 s, 32.98 → 30.38 s and
10.18 → 9.26 s. Both arms reached `m02i`, matched all 7,608 copy sites and
produced byte-identical screen and DAC checkpoints. Both matched the 43 DOS
PCM payloads in order and submitted the same extra request. The request
at DOS frame 1979 moved from 826 ms to 1,066 ms late relative to its picture
anchor in this pair.

Turkana frame 981 took 500 ms in both arms against 103 ms on DOS. The I/O
counter added 260 ms and the beam brackets put about 262 ms in one
AmigaOS window. The file and raw file probes recorded no calls there.
The separate debugger run reached that window from `amiga_audio_sb_block`
at copy ordinal 2082. The speech cache grew from zero to 1,560,576 bytes
while that window was open, at the intro's first digital effect, `tieappr1`.

The TIE outliers shifted between frames in the matched runs. The largest
baseline excess, at frame 1428, included 287 ms inside screen compare and
copy, 172 ms in the two sprite routines and 10 ms in the palette calls.
In the native run the largest excess was at frame 1429. It spent 106 ms
in screen compare and copy, 100 ms in conversion, 82 ms in the two sprite
routines, and 178 ms outside the probes. Its palette calls took 0.45 ms.
Neither frame recorded an AmigaOS window.

| TIE frame | DOS (ms) | 040 baseline (ms) | 040 native (ms) |
|---|---:|---:|---:|
| 1424 | 106 | 240 | 260 |
| 1427 | 103 | 220 | 320 |
| 1428 | 100 | 560 | 260 |
| 1429 | 103 | 300 | 460 |
| 1430 | 103 | 180 | 300 |

Launch frame 1805 fell from 360 to 60 ms, with its palette bracket falling
from 119 to 0.45 ms. Frame 1811 rose from 140 to 400 ms, including 130 ms
of clipped decode and 255 ms outside the probes in the native run.

```sh
cuts=ref/dosbox/runs/INTRO_CUTS/trace
nice -n 10 python3 tools/perf_film.py tmp/palette-040-after --scene intro-full --cpu 68040 --intro-palette-work "$cuts"
nice -n 10 python3 tools/intro_cuts.py palette-work "$cuts" tmp/palette-040-before tmp/palette-040-after
```

Capture the DOS row inputs with their EMS service history. The first
snapshot anchors the two loops past the start of Turkana's slower half.
The original x86 oracle passed 58 comparisons and caught all four plants.
Both live Amiga row captures matched the original's RAM, registers and flags
on replay.

```sh
nice -n 10 python3 tools/pc_run.py native-intro-palette --fastyes --services --time-limit 600 \
    --snapshots turkana@FRONTEND.OVL+e602#880,copy0@FRONTEND.OVL+0616d,compare0@FRONTEND.OVL+06342,copy1@FRONTEND.OVL+0616d#257,compare1@FRONTEND.OVL+06342#257 \
    --exit-after compare1
nice -n 10 make t-intro-palette t-sab-intro-palette
```

The live row replay uses the palette timing image to anchor the capture at
copy ordinal 1881, then identifies the AmigaOS window between ordinals 2081
and 2083. It runs separately from the timing arms.

```sh
. amiga/env.sh
capture="$PWD/tmp/palette-replay"
image="$PWD/tmp/palette-040-after/image/out"
nice -n 10 python3 tests/test_intro_palette.py --fixture "$capture"
port=$(python3 -c 'import socket; s=socket.socket(); s.bind(("127.0.0.1", 0)); print(s.getsockname()[1])')
(cd amiga && DEBUG_PORT="$port" FSUAE_PORT_PINNED=1 FSUAE_CLAIM_STRICT=1 AMIGA_CPU=68040 WARP=1 \
    FSUAE_RUN=../tmp/palette-replay/run XWING_GAME_DIR=../tmp/palette-040-after/game \
    XWING_ELF="$image/XWing.elf" nice -n 10 ./debug.sh "" "$capture/fixture.gdb" "$image/XWing.exe") \
    > "$capture/gdb.log" 2>&1
nice -n 10 python3 tests/test_intro_palette.py --amiga "$capture"
rg '^TURKANA_(OS_BEGIN|IO_OK)' "$capture/gdb.log"
```

#### Launch burst and hangar-prep control

MEASURED on the PAL `a1200-040` preset using one retained full intro run
per row. Launch duration covers the 140 first-copy intervals from frame
1741 to 1881. The burst is the ten intervals ending at 1802–1811.
The preceding hangar-prep shot gives the 100-interval pacing control.

| Build and fixture | Hangar prep (ms/frame) | Launch (s) | Burst (ms/frame) | Rest of launch (ms/frame) |
|---|---:|---:|---:|---:|
| DOS | 102.30 | 7.175 | 51.49 | 51.23 |
| Before short sprite packets (`a0bfdd3`) | 102.40 | 10.62 | 114 | 72.92 |
| Short sprite packets (`79a9b58`) | 102.80 | 10.30 | 130 | 69.23 |
| Ackbar bridge (`0160a16`) | 102.60 | 10.20 | 134 | 68.15 |
| Palette fixture baseline (`0160a16`) | 102.80 | 10.18 | 134 | 68.00 |
| Palette natives (`faa3aed`) | 102.20 | 9.26 | 110 | 62.77 |

After the palette natives, mean ready-to-ready time was 66.26 ms for
launch. Its copy-interval median and p95 were 60 and 80 ms. The burst
median was 80 ms, with one 400 ms interval ending at frame 1811. The
rest of launch still averaged 11.54 ms over DOS.

The caller probes bracket animation, the sprite layer at `+0EBA8`, its
clipped call at `+0EC97`, the auxiliary draw at `+1724C` and the callers
around screen composition and rectangle updates. These are inclusive beam
times. For example, the clipped decoder runs inside the sprite layer and
animation, and C2P can run during composition or pacing. The report uses
the union for time outside the brackets. Rectangle update at `+0DC19` and
its clip path at `+11420` enclose the copies that define the measurement
boundaries. The report omits the partial call from each of those brackets
at either end of each window.

MEASURED in the `faa3aed` PAL 040 run with launch probes, launch took
9.46 s at 67.62 ms mean ready interval. The burst averaged 106.0 ms
per copy interval and the rest 64.62 ms. The hangar-prep control averaged
102.40 ms. The separate sprite census ran the same windows at 104.0,
64.46 and 102.40 ms respectively.

| Inclusive phase, median ms per interval | Hangar prep | Burst | Rest of launch |
|---|---:|---:|---:|
| Clipped decode `+174DA` | 8.15 | 28.66 | 28.25 |
| C2P conversion | 35.74 | 21.18 | 19.33 |
| Screen compare and copy | 6.10 | 3.65 | 2.93 |
| Rectangle clipping `+11420` | 6.66 | 4.30 | 3.48 |
| Rectangle copy `+16792` | 3.74 | 2.24 | 2.08 |
| Auxiliary sprite draw `+1724C` | 0.00 | 0.49 | 0.10 |
| Resource lock `+131BC` | 7.45 | 4.95 | 4.36 |
| Resource release `+1328E` | 0.91 | 0.67 | 0.58 |
| PIT pacing | 22.65 | 0.07 | 0.08 |

The burst median was 80 ms. Its largest interval was 300 ms at frame 1810,
with 230 ms inside the clipped decoder. At frame 1811 the 180 ms interval
included 84 ms in rectangle clipping and 44 ms in post-draw, with 28 ms
in the decoder. An average of 0.63 ms per burst interval fell outside the
probes. The run captured 100 prep and 140 launch pacing calls, with no
file or AmigaOS windows in either shot. Inconsistent beam pairs excluded
from the totals comprised 147 lock or release brackets and one unclipped
draw bracket.

Both PAL runs reached `m02i` and matched all 7,608 DOS copy sites and all
43 DOS PCM payloads in order. Their six screen and DAC checkpoints matched
the palette-native control byte for byte. The work run also submitted the
same extra dogfight request seen in that control.

MEASURED in the DOS input trace, the burst calls the clipped decoder three
times per interval. Two calls clip to all 320 columns of rows 173–199.
The third reaches up to row 87 or 88. The rectangle copy at `+16792` runs
once per frame with width and stride 320. The burst copies 112 rows eight
times and 113 rows twice. The other launch intervals include 49 copies of
27 rows. Each burst interval makes one auxiliary draw with the same origin
`(9, 90)`, dimensions `226 × 91` and X reversal. DOS records 59.5 resource
locks and the same number of releases per burst interval, 53.8 per interval
in the rest of launch and 89.1 per interval in hangar prep.

MEASURED in a separate `faa3aed` PAL 040 sprite census, burst decoding
expanded 226,440 bytes to scratch and wrote 229,980 visible bytes across
the ten intervals. Of 54,190 packets, 14,230 (26.3%) were four to eight
bytes long, including 12,330 repeats. All 50 source refills used the EMS
guard. The clipped decoder processed 5,394 packets per interval in the
60 preceding launch intervals, 5,419 in the burst and 1,631 in the 70
following intervals. Hangar prep averaged 780. The packet counts already
include the short-packet changes.

Repeat the launch measurement after the shared C2P work. If launch still
exceeds the DOS budget, price a four- to eight-byte packet path in the
existing clipped decoder against these same inputs. The decoder must still
produce the original scratch bytes and handle packets split across EMS
pages.

Use the full DOS timing tape for cadence, the DOS cut tape for the work
probe boundaries and a separate diagnostic build for the sprite census.
Pass retained `--intro-shot-work`, `--intro-palette-work` or
`--intro-phases` directories to `cadence` to compare successive builds.

```sh
. amiga/env.sh
timing=ref/dosbox/runs/INTRO_RUN/trace
cuts=ref/dosbox/runs/INTRO_CUTS/trace
nice -n 10 python3 tools/perf_film.py tmp/launch-040-work --scene intro-full --cpu 68040 --intro-launch-work "$cuts"
nice -n 10 python3 tools/perf_film.py tmp/launch-040-census --scene intro-full --cpu 68040 \
    --intro-sprite-census "$timing" --intro-sprite-window launch
nice -n 10 python3 tools/intro_launch.py cadence "$timing" tmp/launch-040-work
nice -n 10 python3 tools/intro_launch.py work "$cuts" tmp/launch-040-work
nice -n 10 python3 tools/intro_sprite_census.py "$timing" tmp/launch-040-census --launch
nice -n 10 python3 tools/frame_interval.py --intro --trace "$timing" --amiga tmp/launch-040-work --amiga tmp/launch-040-census
```

Capture the original inputs through the same DOS end snapshot. The tracer
skips two stack words. At a function entry those are the far return address.
At the sprite call sites they are the source far pointer.

```sh
module=FRONTEND.OVL
probes="$module+0e602:0=frame_a,$module+0e654:0=frame_b"
probes="$probes,$module+0eb62:7=decode_a,$module+0ec97:7=decode_b"
probes="$probes,$module+16792:9=rectangle_blit,$module+11420:3=rectangle_clip"
probes="$probes,$module+131bc:1=resource_lock,$module+1328e:1=resource_unlock,$module+0f08b:6=aux_sprite"
nice -n 10 python3 tools/pc_run.py intro-launch-shapes --fastyes --time-limit 600 \
    --probes "$probes,$module+01c82:0=end" --snapshots "end@$module+01c82" --exit-after end
nice -n 10 python3 tools/intro_launch.py shapes ref/dosbox/runs/intro-launch-shapes/trace "$timing"
```

#### Full intro comparison on both PAL presets

Compare `a0bfdd3`, the build before the short-packet change, with `9931072`,
which includes short packets, the Ackbar bridge native and the palette spans.
Use display-phase instrumentation on both builds with `FASTYES.CFG` and the
stock `a1200-040` and `a1200-030` presets. Run baseline then candidate twice
on each preset, finishing the 040 series before starting the 030 series.
Reuse one diagnostic image per build.

`tools/intro_compare.py` checks the ordered copy sites, screen and DAC
checkpoints, and DOS PCM payloads on every arm. It reports the duration,
median and p95 copy intervals for each scene, the mean ready-to-ready
interval where consecutive frames have ready stamps, and each PCM request's
offset relative to its DOS picture anchor. It identifies spoken blocks by
matching the DOS DMA bytes against the pinned `SPEECH.LFD`. The 43 DOS
digital audio requests include 19 blocks from 16 spoken clips, ending with
`redtwo` at frame 2059. The late requests at 1930, 1979 and 2075 and the
final digital audio request at 2120 are effects.

MEASURED on `a1200-040`, with two runs per build. The original reaches
`m02i` 361.447 s after the first logo copy. The PAL 040 took 399.78 and
399.18 s on the baseline and 387.38 and 386.98 s on the candidate. Each
pair saved 12.2–12.4 s and left launch about two seconds behind DOS.

| Shot | DOS duration (s) | 040 duration, baseline → candidate (s) | 040 median / p95, baseline → candidate (ms) | 040 mean ready interval, baseline → candidate (ms) |
|---|---:|---:|---:|---:|
| Turkana patrol | 29.95 | 35.86–35.88 → 33.02–33.14 | 120 / 160 → 100 / 140 | 122.63–122.76 → 112.97–113.32 |
| TIE attack | 26.58 | 34.16–34.88 → 30.10 | 120 / 200–220 → 100 / 160 | 131.70–134.36 → 115.89–116.01 |
| Ackbar | 7.75 | 11.94–11.96 → 9.52–9.54 | 160 / 200 → 120 / 160 | 157.19–157.63 → 125.33–125.52 |
| Hangar prep | 10.23 | 10.28–10.30 → 10.22 | 100 / 120 → 100 / 120 | 102.89–103.08 → 102.23–102.29 |
| X-Wing launch | 7.175 | 10.54–10.56 → 9.20–9.22 | 80 / 100 → 60 / 80 | 75.43–75.50 → 65.77–65.83 |
| Rolling credits | 121.36 | 120.64–120.78 → 120.68–120.76 | 100 / 120 → 100 / 120 | 101.89–102.02 → 101.90–101.98 |

DOS copy intervals for these shots have medians of 103 ms and p95 near
106 ms. Launch has a 51.49 ms median and 54.92 ms p95. Its mean is
51.25 ms, and the other five shots average 101.98–102.33 ms.

Both 040 candidate runs kept all 19 spoken blocks within the baseline range
of absolute DOS-relative offsets or closer to zero. The second block of
`ackbar2` at frame 1603 moved from 324 ms early to 124–144 ms early.
The second block of `ackbar3` at 1631 moved from 653–673 ms early to
273–373 ms early. The final speech block moved from 76–96 ms late to
36–56 ms late. Both 040 baseline runs also submitted an extra dogfight
effect. Each 040 candidate run submitted exactly the 43 DOS requests.

MEASURED on `a1200-030`, also with two runs per build. The full intro took
370.04 and 369.96 s on the baseline and 369.06 and 369.10 s on the
candidate. Both candidate runs kept the four target shots within 0.16 s
of DOS. The median and p95 held at 100 and 120 ms in the table below,
with 60 ms for both in launch.

| Shot | 030 duration, baseline → candidate (s) | 030 mean ready interval, baseline → candidate (ms) |
|---|---:|---:|
| Turkana patrol | 30.04–30.06 → 30.00–30.02 | 102.69–102.74 → 102.59–102.62 |
| TIE attack | 26.46 → 26.42 | 101.88–101.92 → 101.75–101.79 |
| Ackbar | 7.74 → 7.72–7.74 | 101.79–101.80 → 101.89–102.14 |
| Hangar prep | 10.16–10.22 → 10.18 | 101.88–102.34 → 101.86–101.89 |
| X-Wing launch | 7.10–7.12 → 7.12–7.14 | 50.87–50.99 → 50.89–51.01 |
| Rolling credits | 120.76–120.88 → 120.60–120.66 | 101.99–102.08 → 101.86–101.89 |

The 030 candidate's absolute speech offsets stayed within the 030 baseline
range or moved closer to DOS at all 19 starts. Within either 030 pair each
change was zero or one PAL field. The final speech block stayed 16 ms late
in all four 030 runs. Every 030 run submitted exactly the 43 DOS requests.

All eight runs reached `m02i`, matched the 7,608 DOS copy sites in order
and yielded the same six screen and DAC checkpoints. Five pixel checkpoints
and all six DAC checkpoints matched DOS. The pixel difference is at the
hangar-prep checkpoint, frame 1690. The original-game sprite decode, sprite
draw, mirror span and palette span oracles passed 168, 108, 96 and 58
comparisons respectively. Their sabotage checks and the compute-contract,
IRQ-row and poll-set checks and plants also passed.

The candidate's DOS poll trace records an IRQ at `XWING.EXE+04377`, the
return from a DOS seek, immediately before the tracer records `svc_ret`.
The tracer logs the return at the first execution of that instruction.
The replay input reader places the zero-visit IRQ after that completed
service while keeping its return address and order within the group. The
poll-set tests exercise the ordering and an IRQ at a different address.

At `FRONTEND.OVL+01C82` the credits teardown has cleared the guest VGA
buffer and changed the DAC before the next frame poll. The diagnostic
replay captures the guest state at that label, calls `rt_video_flush`,
and waits for the newly queued Copper list's exact VBI handoff. The
comparison covers every displayed pixel index and DAC entry.

The short PAL 040 replays matched the DOS snapshots at `FRONTEND.OVL+165D4`
after the first VGA copy and at the fourth visit to `FRONTEND.OVL+17929`
after a DAC upload (MEASURED). Both reached the queued Copper handoff and
passed the display and host lockstep checks.

The full deterministic PAL 040 replay and Sound Blaster host lockstep
reached `m02i-intro-played` against the same DOSBox-X reference recorded
with the palette-span build's poll set (MEASURED). Both consumed
144,164,720 service events, 105,498 interrupts, 4,200,514 VGA status
reads, 1,008 DSP status reads and 44 Sound Blaster blocks. The endpoint
checks matched the captured registers, guest RAM, VGA and DAC. The
replay's display capture matched all 64,000 shown pixel indices and
256 DAC entries at the verified Copper handoff.

```sh
nice -n 10 make gen
nice -n 10 python3 tools/reference.py --jobs 1 --polls m02i-intro-played
WARP=1 nice -n 10 make test-amiga AMIGA_CPU=68040 AMIGA_MILESTONE=m02i-intro-played AMIGA_ARGS='--timeout 40000'
```

From the candidate checkout, build the baseline in a separate worktree.
Use a new directory for each capture.

```sh
repo="$PWD"
base="$repo/tmp/intro-ab-baseline"
git worktree add --detach "$base" a0bfdd3
mkdir -p "$base/tmp"
ln -s ../../dos "$base/tmp/dos"
ln -s ../../ref "$base/ref"
(cd "$base" && nice -n 10 make gen)
for cpu in 68040 68030; do
    for pair in 1 2; do
        (cd "$base" && . amiga/env.sh && nice -n 10 python3 tools/perf_film.py "tmp/intro-$cpu-$pair" \
            --scene intro-full --cpu "$cpu" --intro-image tmp/intro-ab-image --intro-phases)
        (. amiga/env.sh && nice -n 10 python3 tools/perf_film.py "tmp/intro-$cpu-$pair" \
            --scene intro-full --cpu "$cpu" --intro-image tmp/intro-ab-image --intro-phases)
    done
done
nice -n 10 python3 tools/intro_compare.py ref/dosbox/runs/INTRO_RUN/trace \
    --baseline "$base"/tmp/intro-68???-[12] --candidate tmp/intro-68???-[12] > tmp/intro-ab.json
```

#### PAL 040 conversion groups

`tools/intro_c2p_groups.py` counts 32-pixel VGA groups changed by each
compare-and-copy, conversion rectangles by physical bitmap, and the
groups whose pixels differ from the previous conversion on that bitmap.
The last count excludes each bitmap's first conversion in a window, whose
prior pixels are outside the capture. Age is the number of completed
copy calls between conversions on the same bitmap. Debugger stops make
this a count and pixel comparison.

MEASURED on the `97fae46` PAL 040 image. Every plane byte matched guest
VGA at each of 46 publications, 23 per bitmap.

| Window | Copies | Groups changed in those copies | Converted bitmap 0 / 1 | Bitmap age (copies) | Different / converted groups at that age |
|---|---:|---:|---:|---:|---:|
| Late Turkana | 18 | 14,426 | 7,880 / 9,850 | 4 | 11,292 / 13,790 |
| TIE attack | 18 | 12,253 | 10,000 / 8,000 | 4 | 9,689 / 14,000 |
| Ackbar | 27 | 10,348 | 8,550 / 6,850 | 6 | 8,176 / 11,960 |
| Hangar prep | 18 | 2,115 | 3,162 / 3,574 | 4 | 1,841 / 2,756 |
| Launch burst | 20 | 2,215 | 5,620 / 5,620 | 4 | 1,873 / 9,000 |

Use the image and FASTYES game tree from `--intro-phases`. The census
ends after the launch window.

```sh
. amiga/env.sh
out="$PWD/tmp/intro-c2p-groups"
image="$PWD/tmp/intro-image/out"
game="$PWD/tmp/intro-040/game"
timing="$PWD/ref/dosbox/runs/INTRO_RUN/trace"
nice -n 10 python3 tools/intro_c2p_groups.py "$out" --dos "$timing"
(cd amiga && AMIGA_CPU=68040 WARP=1 XWING_ELF="$image/XWing.elf" \
    XWING_GAME_DIR="$game" FSUAE_RUN=../tmp/intro-c2p-groups/run \
    nice -n 10 ./debug.sh '' "$out/fixture.gdb" "$image/XWing.exe") > "$out/gdb.log" 2>&1
nice -n 10 python3 tools/intro_c2p_groups.py "$out"
```

#### PAL 040 C2P trials

The one-pass trial adapted Kalms' public-domain
`normal/c2p1x1_8_c5_040.s` from the commit in
`manifest/references.tsv`. The source SHA-256 is
`9fb2c00184c0a69edb41b9d234648ea8f0f1d478b02c745e6f377d36984df716`.
It loaded eight longs in descending order, exchanged the complemented
byte positions in the transpose, used an 8,000-byte plane stride, and
kept the existing full-width and strided wrapper paths. It matched the
195-rectangle planar oracle. In the PAL 040 intro it converted the same
pixels as the current kernel. Late Turkana's conversion took 37.09 ms
per frame versus 36.67 ms, and late TIE attack 40.99 ms versus 40.51 ms.
Their ready-to-ready times rose from 122.60 to 122.99 ms and from 126.51
to 127.23 ms. Ackbar's narrow window converted about 1 ms faster, while
the launch burst took 22.78 ms per conversion versus 21.29 ms. Keep the
existing kernel.

The row-bound trial gives each full-width compare-and-copy row its own
mark from the first differing word through the last. The selected
windows include its marking cost in the copy bracket. The conversion
bracket includes row grouping and C2P. The ready interval includes both.
MEASURED, one full run per arm on the stock PAL 040 preset.

| DOS frames | Shot | Copy ms, baseline → row marks | Conversion ms, baseline → row marks | Ready-to-ready ms, baseline → row marks |
|---|---|---:|---:|---:|
| 881–1027 | Late Turkana | 17.74 → 19.29 | 36.67 → 35.50 | 122.60 → 122.91 |
| 1316–1445 | Late TIE attack | 13.27 → 13.48 | 40.51 → 36.96 | 126.51 → 125.87 |
| 1576–1584 | Ackbar | 12.15 → 13.52 | 33.10 → 27.59 | 128.26 → 124.42 |
| 1641–1740 | Hangar prep | 7.31 → 7.60 | 19.74 → 7.27 | 102.44 → 102.16 |
| 1802–1811 | Launch burst | 3.80 → 4.43 | 21.29 → 7.01 | 74.68 → 59.22 |

The added compare-and-copy work accounts for the saved conversion time
in late Turkana. Hangar prep still runs at the original's cadence.
The launch burst converted 359,680 → 110,080 pixels. Over all 140 launch
intervals, PAL 040 took 9.16 → 7.98 s, against DOS at 7.175 s. The ten
burst intervals took 740 → 580 ms, against DOS at 515 ms. The other 130
intervals took 8.42 → 7.40 s, against DOS at 6.66 s. The baseline and row
trial matched all 7,608 DOS copy sites and had the same six screen and DAC
checkpoints. Both submitted the 43 DOS PCM blocks in order. The baseline
also submitted one extra dogfight effect.

The row-bound image matched all 64,000 VGA pixels at each of 46
publications across both physical bitmaps. The eight launch-burst
publications with a known prior conversion on the same bitmap converted
2,731 groups instead of 9,000, for the same 1,873 changed groups. The
stock C2P oracle passed 195 rectangles and caught all six plants. The
screen compare oracle passed 110 runs and caught all 12 plants, including
one that reuses the previous row's first marked word.

With the row marks and the shared VRAM range change together, the stock
PAL 040 intro took 386.74 s (baseline 387.30 s). All 7,608 copy sites
matched DOS, all six screen and DAC checkpoints matched the baseline,
and all 43 DOS PCM blocks arrived in order. Launch took 7.94 s, including
580 ms in the ten burst intervals. Ackbar took 8.98 s and hangar prep
10.20 s. Late Turkana and late TIE attack ready intervals averaged
122.47 ms and 127.63 ms, against 122.60 ms and 126.51 ms on the baseline.
The integrated build converted the same pixel counts as the row-bound
image throughout the five measured windows, and all 46 captured
publications matched guest VGA (24 in bitmap 0, 22 in bitmap 1).
For the 19 speech blocks, the largest absolute DOS-relative offset from
the matched picture fell from 293 to 133 ms.

The separate four- to eight-byte packet trial inlined one long and the
remaining bytes in the clipped decoder. A literal first reserved the
entire packet in the current EMS chunk and used the existing page-split
path if it did not fit. The x86 oracle passed 176 cases, including the
scratch buffer, segment wraps and both sides of an EMS boundary. All 23
plants were caught. The trial kept the original wide copy marks. It
took 9.08 s over launch and 760 ms in the burst, against 9.16 s and
740 ms in that baseline. Ready-to-ready time in the burst was 75.10 ms
against 74.26 ms. The packet path was dropped.

```sh
nice -n 10 python3 tools/intro_display_phases.py "$timing" tmp/intro-040-base tmp/intro-040-rows \
    --window 881:1027 --window 1316:1445 --window 1576:1584 \
    --window 1641:1740 --window 1802:1811
nice -n 10 python3 tools/intro_launch.py cadence "$timing" tmp/intro-040-base tmp/intro-040-rows
```

### Rolling credits

The rolling credits span DOS frames 2332–3518, after the last speech cue. Three
100-field profiles on the cycle-exact 030 MMU-off preset separate the drawing
work from presentation after the strided screen-copy change. Self shares are
MEASURED. C2P is the sum of the conversion kernel's blocks.

| After DOS frame | Glyphs `+17BA8` | Rectangle blit `+16792` | Palette copy and compare | Screen compare and copy | C2P |
|---|---:|---:|---:|---:|---:|
| 2344 | 4.94% | 2.92% | 12.53% | 2.95% | 32.38% |
| 2700 | 19.08% | 2.63% | 11.27% | 3.86% | 29.39% |
| 3488 | 2.38% | 2.92% | 12.52% | 2.65% | 28.78% |

The palette column sums `+06104` and `+062B6`, the copy and compare of RGB
triples. The two 200-pixel screen copies make 124, 750 and 64 dirty marks over
the next eight frames of those samples. The same windows convert 1,024,000, 1,024,000 and
960,000 pixels. In the dense middle the music IRQ0's POP DS accounts for nine
full-screen fallbacks, eight before IRET at `ADLIB_W.IMS+00A4E` and one before
the BIOS chain at `+00A3B`. The interrupted renderer can hold the source
buffer's segment in DS, whose 64 KiB window also meets VGA. The handler runs
on a private stack, writes no VGA, and the caller's original segment state is
restored. The fallback ignores loads inside that proved IRQ0 path and keeps an
existing renderer fallback active through a field refresh that runs while IRQ0
temporarily owns DS and SS. Both bitmaps retain their own changed rows.

MEASURED on `a1200-040` against the retained step 4 run with the native chunk
copy, with one repeat following the handoff to copy protection. The fixture
matched all 7,608 DOS copy returns on every arm.

| Credits workload | DOS | 040 before | 040 with IRQ0 fix |
|---|---:|---:|---:|
| Complete scroll (s) | 121.361 | 147.220 | 120.640 / 120.620 |
| Median copy interval (ms) | 102.94 | 120 | 100 |
| C2P conversions with pixels | | 2,214 | 1,142 |
| Full-screen C2P conversions | | 2,080 | 0 |
| Extra C2P conversions at an already converted copy ordinal | | 1,030 | 0 |
| Converted pixels | | 134,575,488 | 14,575,872 |

All 1,141 credits frames marked ready on each candidate run reached the Copper.
The VRAM and DAC samples at frames 2344, 2700 and 3488 matched DOS byte for byte.
Playback reached the copy-protection call at `+7983F` with 5,762 FM renders and
2,930 Paula restarts since the credits began. The Enter route also reached that
call after the first 6,252 of the 7,608 DOS copy returns. It recorded 2,242 FM
renders and 1,044 Paula restarts during the shortened credits. The original's
Enter route reaches the same call. Sound Blaster host lockstep passed at `m01`.
The focused checks caught both IRQ0 regressions on the old host image and caught
a disabled ordinary fallback. The production fade check passed six fades and
caught three failures on the plant. The live 040 speech smoke counted 45 blocks
started by `m02i` and 32 completions by its final probe. See the
[full-intro replay and lockstep results](#full-intro-comparison-on-both-pal-presets)
for the final endpoint comparison.

The span trial uses three captured entries at `FRONTEND.OVL+17C5C`, each an
unshadowed 5×8 glyph. It expands mask runs into byte, word and long stores.
The generated loop and the isolated painter both matched x86 RAM, written byte
addresses, registers and live flags at `+17CAE`. MEASURED on the 68020 host core,
the generated loop executed 1,042, 1,052 and 1,027 instructions versus 114, 113
and 110 for the painter and guest writeback. The trial's span checks run in the
host harness and are outside those counts. The credits already track DOS timing
with the display fix, so the span remains an isolated trial.

```sh
trace=ref/dosbox/runs/INTRO_RUN/trace
nice -n 10 python3 tools/perf_film.py tmp/credits-profile --scene intro-full --cpu 68030 --mmu-off \
    --intro-profile --intro-credits "$trace" --intro-image tmp/credits-profile-image
nice -n 10 python3 tools/intro_copy_census.py "$trace" tmp/credits-profile tmp/credits-profile-image/out/XWing.elf --credits
nice -n 10 python3 tools/perf_film.py tmp/credits-040 --scene intro-full --cpu 68040 --intro-phases \
    --intro-image tmp/credits-image
nice -n 10 python3 tools/intro_display_phases.py "$trace" tmp/credits-040
nice -n 10 python3 tools/frame_interval.py --intro --trace "$trace" --amiga tmp/credits-040
nice -n 10 python3 tools/perf_film.py tmp/credits-handoff --scene intro-full --cpu 68040 --intro-phases \
    --intro-handoff "$trace" --intro-image tmp/credits-handoff-image
nice -n 10 python3 tools/perf_film.py tmp/credits-skip --scene intro-full --cpu 68040 \
    --intro-handoff "$trace" --intro-image tmp/credits-handoff-image --intro-skip-at 17000
nice -n 10 python3 tools/pc_run.py credits-dos --fastyes --services --time-limit 600 \
    --snapshots 'start@FRONTEND.OVL+0e654#2727,entry0@FRONTEND.OVL+17c5c,mid@FRONTEND.OVL+0e654#356,entry1@FRONTEND.OVL+17c5c,late@FRONTEND.OVL+0e654#788,entry2@FRONTEND.OVL+17c5c,end@FRONTEND.OVL+01c82' \
    --exit-after end
nice -n 10 python3 tools/pc_run.py credits-dos-skip --fastyes --time-limit 500 \
    --keys 'FRONTEND.OVL+0e654#3083=enter' --snapshots 'end@FRONTEND.OVL+7983f' --exit-after end
nice -n 10 python3 tools/intro_credits_glyph.py ref/dosbox/runs/credits-dos/trace --amiga tmp/credits-handoff
```

### Intro zoom and crawl

MEASURED on the image of `6302e41`, one `tools/perf_film.py --no-profile` run per
scene and CPU with 29 intervals per run. Figures are PAL field time in milliseconds.
The 68020 uses the bare A1200 CPU with Fast RAM, the 68030 the cycle-exact preset, and
the 68040 the non-cycle-exact preset. The DOS reference paces these scenes at about
103 ms per animation frame.

| CPU | Zoom median / mean / range (ms) | Crawl median / mean / range (ms) |
|---|---:|---:|
| 68020 | 500 / 493.8 / 380–660 | 380 / 387.6 / 360–460 |
| 68030 | 100 / 103.4 / 100–120 | 100 / 101.4 / 60–140 |
| 68040 | 100 / 106.2 / 80–140 | 120 / 111.0 / 60–160 |

The scaled crawl row now uses host pointers and a 16.16 step. The x86 oracle
checks both far returns, including the final ADC's flags and the stack writes.
The row alone reduced the measured mean crawl interval from 101.4 to 100.0 ms
on the 68030 and from 111.0 to 107.6 ms on the 68040 (one run each, medians
100 and 120 ms respectively).

In the zoom's first 100 fields, the previous native spent 30.22% in its draw
body, 4.93% in `refill`, 0.45% in `refill1` and 2.28% in `rt_ems_ds`.
`--range rt_hle_zoom_draw refill` showed the pixel stores, repeated row setup
and the stack writes among the hottest instructions. Lines that fit one
source window now run with three host pointers for the source, the column table
and the destination. The stack writes happen once per line. The rewritten
draw body occupied 31.29% over 19 draws, against 18 draws in the earlier window,
and the refill and EMS routines fell out of the top 30. In the 29-interval fixture
the mean moved from 103.4 to 101.4 ms on the 68030 and from 106.9 to 104.8 ms on
the 68040. Both medians stayed at 100 ms.

In the first 24 crawl frames, the original `--display-trace` run logged 48
presents and 9,730 converted rows. The read-only DS annotation and the native's
corresponding path logged 24 presents and 781 converted rows from the first
present on, including two full-screen conversions during startup. DS fallbacks
stayed at zero. Before the change, loading the read-only 905Fh source marked
every row, and the next present converted that backlog on the alternate bitmap
even when it was given a narrow rectangle. The queue now receives the screen
copy's dirty rectangles and converts the affected rows of the available bitmap.
The 68040 crawl's median and mean moved from 120 and 104.8 ms to 100 and 99.3 ms
after the display change. The 68030 held at a 100 ms median and its mean moved
from 100.7 to 100.0 ms.

With all of the intro changes, the same 68020 fixture measured the zoom at a
median of 420 ms (mean 435.2 ms) and the crawl at 140 ms (mean 150.3 ms).

The sprite decoder and unclipped draw read each contiguous six-byte header
through one checked source window. The draw keeps the destination origin in an
address register. Their shared copy uses the block mover directly when the
bytes fit the current window, and keeps the guarded chunk walk at a boundary.
The original x86 comparisons covered 156 decoder runs and 104 draw runs.

MEASURED on the 68030 by capturing 100 fields after `--frames 15` and reporting
12 complete draw intervals (`tools/profile_report.py --draws FE_7F54A 12` for the
crawl and `--draws FE_16A42 12` for the zoom). Each arm entered its native 12
times. The columns sum the native's text range (`rt_hle_sprite_decode` to
`rt_hle_sprite_draw`, or `rt_hle_sprite_draw` to `rt_hle_zoom_draw`) and the
shared copy and refill range (`refill1` to `fill`).

| Window | Cycle units before | Cycle units after |
|---|---:|---:|
| Crawl sprite decode and helpers | 5,213,166 | 5,009,798 |
| Zoom sprite draw and helpers | 5,984,539 | 5,389,450 |

Both scenes held a 100 ms median in the 29-interval fixture. The 68030 means
were 101.4 to 102.1 ms for the zoom and 100.0 to 100.7 ms for the crawl. The
68040 means were 104.1 to 102.8 ms and 99.3 to 100.0 ms respectively. The guest's
timer wait controls the pace once the draws fit its interval.

## Flight profiles

Use in-game flight windows to rank work. Keep m17 as the combat-film fidelity
and regression fixture. The flight advances with the frame interval, so frame
speed and loading can change what a live window shows. Match the workload before
comparing costs. The route into the first historical mission's flight reaches
it without calling the C library's `srand` or `rand` or FLIGHT's seed routine
`+28567` (MEASURED). [Owner decisions](design.md#owner-decisions)

In the owner's play, three 15 s PC-sample windows cover a nebula, a large vector
ship and a hyperspace jump (MEASURED, FS-UAE 68030 at full speed, image `7a2f625`
with the object-scan trial). Shares below about 2% are within sampling noise.

| Cost | Pooled share | Notes |
|---|---:|---|
| Scanline walk (`span_walk`) | 21.5% | |
| Scaled sprite draw | 12.9% | Up to 26% in the nebula, including the cell fills `+24A4F`, `+235FE` and `sprite_row` |
| C2P | 7.9% | |
| Music driver | 7.2% | Spread across the driver |
| Hyperspace loading | 6.1% | 16.6% of the jump window. The `getc_loop` native's gain falls outside the meter's load-free windows |
| Generated polygon and object routines | About 6% | `+1C288`, `+26A20`, `+1D846`, `+1A1FE`, `+03710`, `+1F751`, each at most 1.2% |
| Other natives | | Starfield 3.6%, coverage scan 3.1%, edge projection 2.8%, proximity test 2.3%, object scan 1.2% |

On the 68030 model, entry into flight spends 92 fields in FRONTEND's hangar exit
and 94 in the FLIGHT resource reader at `+18856` before the first flight frame
(MEASURED). `tools/perf_film.py --cpu 68040 --no-profile` on FS-UAE, image
`0bbb84e`, measured a 160 ms median frame in m17 and 60 ms in Enter Sim, one
run per window. The 68030 medians in that comparison were 180 ms and 80 ms.

#### First historical mission

MEASURED at `97fae46`, with hands off the controls after cockpit entry.
On the PAL 68030 model (MMU off), the 100-field profile after flight poll
300 contains 20 complete poll-to-poll intervals. They averaged 94.62 ms
(median 90.34 ms, range 83.07–152.78 ms), with time calibrated against the
profile's field lengths. DOS m13 polls 300–400 averaged 17.0 ms (median
17.2 ms, range 13.6–17.8 ms). The mission and in-flight input match.
Flight integrates over the time each frame took, so the two windows cover
different amounts of flight and their objects can move between frames.

| Amiga routines, self time | Mean ms per complete frame |
|---|---:|
| C2P kernel and wrapper | 1.22 |
| Display preparation and publication | 1.94 |
| Paula FM sample rendering | 3.92 |
| VRAM write tracking | 0.26 |
| Other work | 87.28 |

Publication includes dirty-row management, palette preparation and the
display part of the VBI handler. The address-based measurement includes
the handler's own field counters and interrupt bookkeeping. Input and FM
calls in the handler have their own addresses. FM sample rendering covers
the render bodies, including inlined mixing. FM voice management and the
translated music sequencer fall under other work.

```sh
. amiga/env.sh
nice -n 10 python3 tools/frame_interval.py m13-mission-flight --from 0
nice -n 10 python3 tools/perf_film.py tmp/m13-live --scene flight --keep-capture
nice -n 10 python3 tools/flight_costs.py tmp/m13-live
```

### Nebula film

`tools/perf_film.py --scene nebulae` covers three nebulae in view at 182 ms per
frame. `--scene explosion` covers an explosion with the film playing after P at
about 200 ms per frame (MEASURED, `NEBULAE.CLP`, 100 fields per window on the
68030 model, image `bbe1945`). Take routine shares from `tools/profile_tree.py`.

In the nebulae window at `795278e`, `sprite_row` accounted for 15.1% and the
generated fill `+235FE` for 2.0% (MEASURED). The cell stores took 3.3%, packet
decode 2.9%, span head and window check 2.9%, and clipped loop 4.3%. The clipped
loop measured 191 cycle units per span test. The 362-byte path from `cl_reload`
through `cl_drawn` exceeds the 68030's 256-byte instruction cache, so its draws
evict the loop. The decode and layout results are in [steps 31–34](#steps).

In the explosion window at `7ebfbb9`, the polygon dispatcher
`FLIGHT.OVL+1C288` accounted for 21.5% inclusive over 405 calls (MEASURED).
Its own code took 3.3%, with the hottest instruction at 0.1% in the profile at
`c4ef877`. Edges at `+21DF8` took 4.6%, including 3.6% in `edge_project`. The
edge emitter took 3.8% across `+20873`, its steppers and `+20768`. Its two
polygon handlers, `+202C0` and `+1E900`, took 1.8% and 1.1% in their own code.

The music driver took 10.4% in the explosion window and 0.42% in the nebulae
window before play (MEASURED, `7ebfbb9`). The explosion's 100 fields took 589
IRQ0 deliveries, or 294 Hz with PIT divisor 1000h. The sequencer `+017E0` ran
582 times and averaged 1,282 guest instructions per tick while music played.
Track lookup `+007D8` took 4.0%, the player loop 0.9% and event reading and
dispatch 1.8%. The OPL writes at `+04BCB` took 0.5% and `rt_out8` 0.2%.

### Shared poll points

The track lookup walks the sound's chunks from the start on each event. It
compares four-byte tags and reads each big-endian length through `+00AA2`
using the C runtime shifts `+04E9A` and `+04EEA`. The lookup uses the sound
table `[70Ah]`, header size `[70Eh]`, sound, tag and index and returns a far
pointer. The native trial for `+007DE..+00904` passed its x86 oracle and
plants and brought the music driver to 7.2% of the explosion window (MEASURED,
one run). Its shift helper is also reachable through `+0310F`, `+0313E` and
`+0A56`. With translator `d4f037b`, removing `+04EEE` from the poll set for
all callers stalled lockstep at interrupt 1,788 of 32,215. With AmigaXDev
`c974729` preserving shared heads, visits skipped by the native stalled lockstep
at interrupt 93 (MEASURED).

The edge emitter has the same constraint. The row `+20873..+20ADA` and its
steppers reach the append at `+1EE40`, which writes records to the span lists
at `[2DBA]` with line heads at `D016h`. Thirteen outside call sites also reach
loop head `+1EE6D`, including `+1EB4A`, `+1ED1B` and `+2022B` (DERIVED from the
generated IR and poll points). Both cases need private copies of shared
callees and a tracer that skips their poll visits and deliveries while the
row runs, followed by fresh DOS references.

### Hyperspace arrival

Profile the arrival at the start of X-Wing mission 4 of 6 with
`tools/perf_film.py --scene hyperspace`. The capture covers 600 fields from
the first cockpit frame at field 9,785, split into six captures. Use
`tools/route_shots.py --from 9700 --every 4` to identify the views (MEASURED,
68030 model, image `d78b2c2`, one run).

The jump and slowdown streaks averaged 100 ms per frame, with 28–44 ms in
outside views and 48 ms back in the cockpit afterward. During the streaks the
scanline walk took 29%, generated FLIGHT code 27% (`+1C288` 3.5%, `+1E900`
2.3%), C2P 12% and audio 9%. The longest streaks took up to 10 fields with
about 3,150 spans per frame, against 790 spans at the start of the jump.
At `b9d27c6`, seven of the worst frames spent 36% in the walk, 9% in edge
emitter routines, 10% in C2P and 6.8% in span sorts (MEASURED,
`tools/perf_frames.py`). [Steps 35–39](#steps) saved about 4% of a worst frame.
Saving one field from a nine-field frame needs about 11% (DERIVED).

For a walk state rewrite, hold the lists and span list as host pointers and
write back `[2F1E]`, `[2F20]`, `[2F28]`, `[2F44]` and `[2F46]` once per line or
exit through `CKPT` and `sw_back`. An estimated 20–30% saving in the walk
would take 7–10% off a worst frame (INFERRED). The hot path spans several
instruction cache capacities, so a layout change moves misses between blocks.

In the `97fae46` baseline, nine complete frames in captures 1 and 3 had
2,326–2,622 emitted spans and took 7–9 fields (MEASURED, one run). The
line loop and scanline walk together took 41.2% inclusive, of which the
span emitter accounted for 11.7% and span sorting 5.2% of frame time.
The polygon dispatcher `+1C288` took 24.0% inclusive and 3.7% in its own
code. Of its descendants, the edge emitter `+20873` took 9.9% inclusive.
Steppers `+1F7EF` and `+1F751` took 3.4% and 2.7% in their own code.
Price a local walk change before replacing one dispatcher or changing
the poll set.

```sh
. amiga/env.sh
nice -n 10 python3 tools/perf_film.py tmp/p8-streak --scene hyperspace --keep-capture
nice -n 10 python3 tools/perf_frames.py tmp/p8-streak --min-spans 2300
# Ranges are zero-based, half-open field offsets for this run.
nice -n 10 python3 tools/profile_tree.py amiga/out/XWing.elf tmp/p8-streak/profile-{1,2,3}.bin \
    --fields 48:93 --fields 206:231
```

Reusing the selected edge's register index saved work in the merge.
It removed one index rebuild while preserving the existing list
cursors and the resolver checkpoint. Across frames with at least 2,000
spans in captures 1 and 3, the walk took 1,123 cycle units per span
in the baseline and 1,131 in the trial (11 and 12 frames, one run per
arm). In capture 1, the two-list comparison at `+227F1` fell from 56.3
to 54.0 units per visit and the selected-edge block at `+2280D` from
64.0 to 56.9. The following dispatch at `+228CE` rose from 63.3 to
68.0. The branch mix also changed with the frames, so these costs
measure the blocks with each run's inputs. The trial was dropped.
Reproduce the block totals and counts on each arm's first capture with:

```sh
nice -n 10 python3 tools/profile_report.py "$capture" "$elf" \
    --range w227F1 w227FF --range w2280D w22836 --range w228CE w228F2 \
    --count w227F1 --count w2280D --count w228CE
```

On returning from the outside view, the cockpit stalls for 23 fields
(0.46 s). The RLE blit `+1ABFE` spends 10.3% in the `rep stosb` at `+1AC64`
and 6.3% in its decode. VRAM write tracking takes 19.5% and the scanline walk
15.7% (MEASURED). A separate 77-field stretch at the end of the jump includes
a file load and seven frames. The host filesystem and AmigaOS account for
12.8% of that stretch, `rt_int21` 5.9%, `beginIO` 4.4% and `getc_loop` 2.7%.
The timing of that load depends on the drive.

The production VRAM change routes marks up to 320 bytes through the
single-row helper. Wrapped, clipped and multi-row writes use the general
path, which tails into the frame clipper and saves the segment distance
only when splitting a wrapped range.

MEASURED on the PAL 68030 with the same route and production DAC batching
in both images. Only `rt_entry.o` changed. The first cockpit redraw had
15,716 decoder iterations, 14,650 repeat packets and 16,331 VRAM-mark
calls in both runs. The inclusive redraw routine `FLIGHT.OVL+13262`
took 11,486,467 → 10,409,258 cycle units, about 21 ms less. VRAM marks
averaged 256 → 194 cycle units per call.

The host geometry oracle covered row and segment crossings, frame
clipping and wrap, together with the IRQ fallback. It caught the
short-mark sabotage. The regenerated DS fallback plant passed m01
with four fallback calls, and the shown-frame check caught the
fallback-disabled control.

The surrounding poll-to-poll interval was 443.58 → 452.65 ms. It included
one scanline walk in the baseline and two in the candidate. Walk cost
rose by 1,045,753 cycle units, about 21 ms, in the candidate's interval.
Live flight timing affects the work around the redraw. A diagnostic
trial that omitted production DAC batching was excluded from this
comparison.

```sh
nice -n 10 python3 tools/flight_costs.py tmp/p8-streak --elf amiga/out/XWing.elf
# Capture 2's selected fields in the baseline. Adjust for each run's recorded start field.
nice -n 10 python3 tools/profile_tree.py amiga/out/XWing.elf tmp/p8-streak/profile-2.bin --fields 48:70
```

## Gate 7 validation

### Flight lockstep

On the final row-marking and VRAM range build (`0aa5187`), the Sound Blaster
host harness passed DOSBox-X lockstep from boot at both flight milestones
(MEASURED).

| Milestone | Service events | Hardware interrupts |
|---|---:|---:|
| `m12-training-flight` | 40,106,116 | 32,215 |
| `m17-combat-film` | 17,509,412 | 14,765 |

```sh
nice -n 10 make -j2 t-resume-m12-training-flight t-resume-m17-combat-film
```

### Full-intro replay

The final PAL 68040 diagnostic image reached `m02i-intro-played` with the
same DOSBox-X tape as the [earlier full-intro check](#full-intro-comparison-on-both-pal-presets).
The replay's generated hooks, equates and poll points matched byte for byte.
The endpoint verified all 144,164,720 service events, 105,498 interrupts,
4,200,514 VGA status reads, 1,008 DSP status reads and 44 Sound Blaster blocks.

All 17 captured files matched the DOS-verified replay byte for byte,
including the registers, guest state, RAM, EMS pages, eight bitplanes and
palette. At the final Copper handoff, all 64,000 shown pixel indices and
256 DAC entries also matched the DOS snapshot directly (MEASURED).

### Combat-film regression

MEASURED over 59 complete m17 frame intervals, one normal-speed PAL run
per arm. The baseline is `97fae46`. The candidate has the per-row screen
marks and the VRAM range change. The fixture disables the MMU on both
presets. The prescribed cut and camera are indexed by presents.

| CPU | Baseline median / mean / range (ms) | Final median / mean / range (ms) |
|---|---:|---:|
| 68030 | 180 / 176.3 / 140–220 | 180 / 176.6 / 160–220 |
| 68040 | 140 / 141.0 / 120–180 | 140 / 139.7 / 100–180 |

The normal `make amiga` image has the same loadable hunks and relocations
as the measured candidate. In both arms, the fixture reached
`XWING_PERF_OK` with 60 frame observations on each CPU.

```sh
. amiga/env.sh
for cpu in 68030 68040; do
    WARP=0 nice -n 10 python3 tools/perf_film.py "tmp/gate7-m17-$cpu" \
        --scene film --cpu "$cpu" --no-profile
done
```

## Cost model

`tools/cost_model.json` is fit on the measurement model (`--calibrate`, a 100-field capture
of the combat film's window, 56,032 generated PCs): per instruction 0.679, per code byte
1.045 (0.593 inside a cached loop), read 1.100, write 3.453, taken transfer 7.091 (0 inside a
cached loop), mul/div 25.036; unsigned register long arithmetic keeps SWOTL's probed 4.125.
R² 0.810, the model 7.1% under the measured generated cycles. Recalibrate after a change to
the measurement model or when the meter and a capture disagree, then rerun `--plant-check`.

## Baseline (2026-11-19, the image at `60d0de7` plus the instruments)

Model cycles with the weights above, MEASURED. Per frame without poll tests is the
production estimate: production has no poll tests.

| Window | Instrument | Figure |
|---|---|---|
| m12 training flight, 50 frames | meter | 527,209,596 model cycles: 10.54M per frame, 10.31M without poll tests (2.2%). Runtime 19.4%; the EMS ES guard (`rt_ems_es` and its generated cold sections) 18.4%. The same counts in two runs. Plant: 8 NOPs at `FLT_22E3E` add exactly 210,472 instructions, 420,944 bytes and 582,689 model cycles |
| m06 concourse, 500,000 visits to `menu` | meter | 2,412,226,722 model cycles. Runtime 47.9% (`rt_int33` 7.9%, `push_frame` 7.9%, `rt_ems_segments` 6.3%); poll tests 1.0%. Mostly the menu's mouse-polling wait, at the reference's iteration count |
| m13 mission flight, 100 frames | meter | 675,549,750 model cycles: 6.76M per frame, 5.92M without poll tests (12.4% of the window, a wait). Runtime 11.4%; EMS ES guard 10.0% |
| m17 combat film, 50 frames | meter | 643,272,229 model cycles: 12.87M per frame, 12.57M without poll tests (2.3%). Runtime 20.8%; EMS ES guard 20.6% |
| m17 combat film, 59 frame intervals | frames fixture | median 360 ms per frame, mean 351 ms, range 220–440 ms; two runs of the same image, medians 360 and 360 ms, means 351.2 and 351.5 ms |
| m17 combat film, planted (8 NOPs at `FLT_22E3E`) | frames fixture, profile | the same intervals; `FLT_22E3E` 2.61% → 2.69% with the same 3,459 calls |
| m17 combat film, 100 fields | profile | generated 64.7%, runtime and platform 29.0% (`rt_ems_es` 13.5%) |
| intro's Star Destroyer scene, 29 frame intervals (the image at `b5dda4c`, step 6) | frames fixture, `--scene intro` | two runs: medians 520 and 520 ms, means 534.5 and 531.7 ms, range 380–700 ms |
| intro's Star Destroyer scene, 100 fields (`b5dda4c`) | profile | generated 57.8%, runtime and platform 36.8% (`rt_ems_ds` 9.0%, `rt_ems_es_miss` 8.0%, `vram_span` 5.5%, `guard` 4.2%); FRONTEND+174DA 26.4%, +165D9 24.3% |

Playback against live flight (open-work 1): per frame the film's window costs about twice
m13's (12.57M against 5.92M model cycles without poll tests), but the two windows show
different scenes, so this does not settle whether playback costs what the same flight
would live.

## Steps

Each step is one commit with its before and after figures; the meter runs are lockstep
checks, the frames figures come from `tools/ab_runs.py film` with three interleaved runs per
arm. MEASURED.

| Step | Change | Meter | Frames fixture (m17) |
|---|---|---|---|
| 2 | The EMS guard's one-entry cache per segment register (`rt_entry.s` `EMS_GUARD`, `ems.c`): the last segment, the offsets of its frame page and the base. Emptied by every change of the fast table; held over IRQ0's handler, which production delivers at any instruction. Controls: `ems_guard_problems` in every lockstep run; sabotages `ems-cache` and `ems-cache-irq` | m17 643,269,278 → 577,337,240 (−10.25%); m12 527,206,672 → 479,515,474 (−9.05%); generated code unchanged | run medians 360, 360, 360 → 320, 320, 320 ms; means 355.1 → 313.3 ms; `rt_ems_es` 13.1% → 4.9% of the profile |
| 5 | Video stores through DS (owner decision 2026-11-23, [translator design](translator-design.md) D9): FRONTEND and FLIGHT mark stores through DS only in `annotations/vram-ds.csv`'s code; elsewhere a DS load at the frame, or listed code left with DS there, marks the whole frame (`rt_vram_ds`, counted). Mark sites 11,569 → 4,972 in FLIGHT, 8,986 → 8,232 in FRONTEND. Controls: host lockstep at m01, m02 and m17 with the shown-frame check, no fallback taken; `make t-vram-ds-plant`; sabotage `vram` | m17 577,419,899 → 490,846,571 (−14.99%; 50 more guest instructions of 34,330,454, the HEAD arm run from boot and the step's resumed); m12 479,579,935 → 405,890,497 (−15.37%); the biggest deltas `mov m16[disp], r16` −16.6M and `mov m16[di], r16` −9.6M | run medians 320, 320, 320 → 280, 280, 280 ms; means 314.8 → 271.0 ms |
| 6 | The EMS guards ([translator design](translator-design.md), the EMS model): a non-string access checks the one-entry cache inline (the segment, the page's first offset, the end) and loads the base, entering `rt_ems_es_miss`/`rt_ems_ds_miss` on a miss; an ES guard repeated over the same operand, ES and its registers unchanged since the last, is dropped (`lower.ems_held`; 472 sites, about 1.5% of m17's guard executions, DERIVED from step 5's meter). Controls: the differential tests' cache states and `emshold` blocks, `ems_guard_problems` in every lockstep run, sabotages of the hit's three checks and of a guard held across an ES or offset-register change | m17 490,843,619 → 480,940,571 (−2.02%; runtime −38.8M, generated +28.9M); m12 405,887,573 → 396,002,991 (−2.44%; runtime −28.1M, generated +18.2M) | run medians 280, 280, 280 → 260, 260, 260 ms; means 271.6 → 259.5 ms |
| 7 | The intro's compare-and-copy ([translator design](translator-design.md), the EMS model and D9): the EMS guard cache holds the run of adjacent frame pages around an access that share its displacement, and an access across pages of one displacement decides in `EMS_GUARD` instead of the C path, so the compare's restarts over four store pages hit it; a byte or word video store marks through `rt_vram_mark_short`, without a call within a row. Controls: `ems_guard_problems` with an access in each page through the cache and the sabotage `ems-cache-run`; `vram_mark_problems` against `rt_vram_mark` over row, frame and offset edges and the sabotage `vram-short` | m17 480,940,571 → 480,285,181 (−0.14%; runtime −655,391, generated unchanged); m12 396,002,991 → 393,431,875 (−0.65%; runtime −2,571,117, generated unchanged) | run medians 260, 260, 260 → 260, 260, 260 ms; means 259.8 → 261.0 ms. The intro (`--scene intro`): medians 520, 520 → 460, 480 ms; means 534.5, 531.7 → 469.0, 469.7 ms; the profile's runtime and platform 36.8% → 24.0% (`rt_ems_es_miss` 8.0% and `guard` 4.2% → none) |
| 8 | The intro's sprite decoder ([translator design](translator-design.md), the EMS model and D11): one string element through one operand (LODS, STOS, SCAS, a MOVS or CMPS operand alone in its segment, no REP) checks the EMS guard's cache inline for its own bytes, whatever DF is; REP MOVS and REP STOS with CX at most `REP_SHORT` (3) run the element body (break-even 3.6 to 5 elements, DERIVED from the emitted code). Controls: the differential tests' cache states for single elements and the boundary corpus's REP counts 0 to 3 and 6 to 9; `ems_guard_problems` in every lockstep run | m17 480,285,181 → 479,818,228 (−0.10%; `rep stosw` −494,302); m12 393,431,875 → 393,119,868 (−0.08%; runtime −290,676) | run medians 260, 260, 260 → 260, 260, 260 ms; means 260.6 → 259.9 ms. The intro: medians 460, 480 → 440, 440 ms; means 469.0, 469.7 → 448.3, 449.7 ms; `rt_ems_ds` 9.65% → 2.63% of the profile. Its window lies earlier in the song (the scene loaded at field 6,603 against 6,933), so the FM render's share differs by the window's notes (INFERRED) |
| 10 | The EMS guard's CCR and out-of-line path ([translator design](translator-design.md), the EMS model): the CCR is saved around the main path's check only when a flag valid in it is still read (`lower.ccr_live_in`), X is kept out of line only where it carries the guest CF in, a cache hit returns at once, and d7 is no longer saved (free as the guard opens the instruction). The out-of-line path 73.3 → 59.0 model cycles per entry over the same 534,386 entries in m17 (MEASURED per label). Controls: the boundary corpus's flags across an ES access to their JNE and an ADD's CF in X across an ADC's guard, the stub of the EMS calls returning the CCR inverted; the sabotage of an out-of-line path losing X; host lockstep at m01 and the Amiga replay at m01 | m17 479,818,228 → 458,350,103 (−4.47%; generated −21.5M, `?` −16.9M); m12 393,119,868 → 377,917,037 (−3.87%; generated −15.2M); static generated bytes −83,300 | run medians 260, 260, 260 → 260, 260, 260 ms; means 260.0, 260.0, 259.7 → 253.6, 253.9, 253.6 ms (window 767 → 748 fields). The intro: medians 440, 440 → 420, 420 ms; means 448.3, 447.6 → 420.7, 420.7 ms; FRONTEND 41.3 → 38.6 cycle units per guest instruction |
| 11 | Video stores through SS not checked (owner decision 2026-11-25, [translator design](translator-design.md) D9): FRONTEND and FLIGHT mark no store through SS; an SS load of 9001h–AF9Fh, in any code, marks the whole frame (`rt_vram_ds`), and each present keeps marking it while DS or SS is there. The check was 662,484 executions at 743 sites in m17, none marking (step 10's meter). Controls: host lockstep at m01 with the shown-frame check; `make t-vram-ds-plant`; no fallback in m17 (video DS fallbacks 0) | m17 458,350,103 → 438,150,497 (−4.41%; generated only, `mov m16[bp], r16` −10.8M; 4 more guest instructions in the window, 34,330,508 against 34,330,504, both runs in lockstep with 0 problems); static generated bytes −329,654 | run medians 260, 260 → 240, 240 ms; means 254.9, 254.9 → 242.7, 243.4 ms (window 752 → 716, 718 fields) |
| 11 | Video checks through ES ([translator design](translator-design.md) D9): a store, or a STOS or MOVS element without REP, behind its ES guard is checked by the guard, whose main path compares ES with 9001h; out of line, D001h or above takes the guard and 9001h–AF9Fh marks the stores (`lower.ems_guard`). The checks were 475,059 executions in m17, 473,615 behind a guard, 431,922 skipping, none with ES at D001h or above (step 11's meter). Controls: the m68k differential's EMS cases lowered for FRONTEND and FLIGHT check each mark's call, offset, bytes and distance at ES 9000h, 9001h, AF9Fh, AFA0h and D001h (`vram_diffs`); the boundary case ems-hold:carry in X to a video store; the sabotage of 9001h, AFA0h and X on the video path; host lockstep at m01 with the shown-frame check | m17 438,150,497 → 429,259,823 (−2.03%; generated only, video checks 14.3M → 0.8M by `tools/overhead_census.py`; 34,330,508 guest instructions in both, in lockstep with 0 problems, 0 video DS fallbacks); static generated bytes +33,328 | run medians 240, 240 → 240, 240 ms; means 243.7, 243.4 → 240.3, 238.3 ms (window 719, 718 → 709, 703 fields; two runs per arm, below the fixture's resolution) |
| 12 | The cell walk's clear (D16, `translator/smc.py`): a dropped cell cache is cleared only over the offsets decoded since the last clear, eight longs per loop. The clear was 6.27M model cycles in m17, 97 clears of 7,711 longs each (step 11's meter). Controls: `make test-blocks`' walks over warm and dropped caches; the sabotage of the extent's end and start; m17 in lockstep | m17 429,259,823 → 423,219,363 (−1.41%; the walk only, its clear 6.27M → 0.15M, its decode +0.08M; generated code and runtime unchanged, 34,330,508 guest instructions, 0 problems) | run medians 240, 240 → 240, 240 ms; means 240.3, 238.3 → 239.3, 236.6 ms (window 709, 703 → 706, 698 fields; two runs, below the fixture's resolution) |
| 13 | The intro's compare-and-copy native (owner decision 2026-11-25, `annotations/hle.csv` `screen_compare`, `src/runtime/compute_screen.s`): a full-width rectangle compared in longs, each differing word written to the copy and the screen, the copy guarded once over its range and the screen's changed span marked once; every other entry declines before any mutation. Controls: `make t-screen-compare` (the original x86 under `tools/compute_oracle.py` against the native on the recorded entries and boundary and decline cases) and its 8 plants; host lockstep at m01 and over the intro (m02i: 105,528 interrupts, 106,068 OPL writes, 44 Sound Blaster blocks, 0 problems); the Sound Blaster build. Arms: the tree with and without the row | m17 423,190,553 → 423,098,481 (−0.02%; the native never runs in its window; each arm against its own reference, recorded under its poll set, 34,430,848 and 34,430,667 guest instructions: not a matched workload, no claim) | run medians 260, 260, 260 → 260, 260, 240 ms; means 249.8, 250.2, 250.5 → 248.5, 249.5, 247.5 ms (ranges overlap, no claim). The intro (`--scene intro`): medians 440, 440 → 200, 200 ms; means 436.6, 435.9 → 215.9, 215.9 ms (window 633, 632 → 313, 313 fields); in the profile FRONTEND+165D9 28.6% → none, runtime and platform 22.0% → 17.3%, the sprite decoder +174DA 32.3% → 56.1% |
| 13 | The intro's sprite decoder native (owner decisions 2026-11-25 and 2026-11-27, `annotations/hle.csv` `sprite_decode` with excludes G, `src/runtime/compute_sprite.s`; in one pass since step 16): the sprite's lines walked twice, a first pass reading the source through `rt_ems_ds` and declining a control past its line, a coded line past the scratch buffer or a span past its window, a second writing the destination, the scratch buffer and the stack words the original leaves; every entry whose destination window meets the scratch buffer, the driver's DS (the IRQ0 footprint's class G, which the plain-line copy's sync accesses hold) or the stack declines before any mutation, and those copy points leave the sync set with the row's loop heads (RC5). Controls: `make t-sprite-decode` (the original x86 under `tools/compute_oracle.py` against the native on the recorded entries and synthetic and decline cases, 98 runs) and its 10 plants; `make t-irq-rows` and its 2 plants; host lockstep at m01 and over the intro; the Sound Blaster build. Arms: the tree with and without the row | not run: the row is FRONTEND's, outside m17's window | not run (as the meter). The intro (`--scene intro`, the arm without the row's runs 2 and 3 interleaved with the arm's): medians 200, 200 → 120, 120 ms; means 216.6, 217.2 → 128.3, 126.9 ms (window 314, 315 → 186, 184 fields); in the profile FRONTEND+174DA 56.1% → none, `rt_hle_sprite_decode` 36.9% and its helpers (`fill`, `mb`, `copy`) about 8.5%, runtime and platform 17.8%, 17.2% → 65.2%, 65.5% |
| 13 | FLIGHT's span sorts native (owner decision 2026-11-25, `annotations/hle.csv` `span_sort4` and `span_sort3`, rows with continuations, `src/runtime/compute_spans.s`): the two bubble sorts in FLIGHT.OVL+22541's frame setup, stable from any state, replaced by an insertion sort in place with the keys read once, the registers and flags of the original's last pass left; every other entry declines before any write. Controls: `make t-span-sort` (the original x86 under `tools/compute_oracle.py` against the native on the recorded m17 entries and synthetic and decline cases, 96 runs) and its 10 plants; host lockstep at m12 and m17 (bypassed: 14,754 interrupts, 7,213 OPL writes, 4 Sound Blaster blocks, 0 problems); the Sound Blaster build. Arms: the tree with and without the rows | m17 423,418,627 → 410,205,367 (−3.12%; generated −23,575,073, runtime +10,361,813; each arm against the reference recorded under its poll set, 34,430,108 and 31,807,887 guest instructions, 31,801,167 each outside the rows: the same workload; the rows entered 6,720 times, none declined) | run medians 260, 260, 260 → 240, 240, 240 ms; means 250.8, 250.8, 249.8 → 239.3, 240.7, 240.3 ms (window 740, 740, 737 → 706, 710, 709 fields); in the profile FLIGHT.OVL+22541 11.0% → 6.9%, `span_sort` 1.5%, runtime and platform 17.7% → 20.6% (means of the three runs) |
| 13 | FLIGHT's scanline walk native (owner decisions 2026-11-25 and 2026-11-28, `annotations/hle.csv` `span_walk`, a row with a continuation, five exits and four entries, excludes G, `src/runtime/compute_walk.s`): FLIGHT.OVL+22780..+22DD8 with the span emitter (+22DDF, +22E3E), one line of FLIGHT.OVL+22541's span buffer in the original's instructions and order, the resolver (+22F2C, its far call at +231FF) generated between the exits and entries; class G bounded by the music driver's DOS memory block. Controls: `make t-span-walk` (the original x86 under `tools/compute_oracle.py` against the native, chained over lines from the recorded m12 and m17 entries, synthetic and decline cases, 742 runs) and its 13 plants; t-compute-contract, t-compute-code-writes, t-irq-rows and their sabotage; host lockstep at m12 and m17 bypassed (m17: 14,754 interrupts, 7,213 OPL writes, 4 Sound Blaster blocks, 0 problems) against the flight references re-recorded under the new poll set; the Sound Blaster build. Arms: the tree with and without the row | m17 410,205,367 → 405,493,492 (−1.15%; generated −50,368,859, runtime +38,773,452; 31,807,887 and 27,014,883 guest instructions, 26,968,553 each outside +22780..+22F2C: the same workload; the row entered 23,165 times, none declined) | run medians 240, 240, 240 → 240, 240, 240 ms; means 240.0, 241.4, 240.3 → 242.7, 243.7, 242.4 ms (window 708, 712, 709 → 716, 719, 715 fields): no gain, the means about 1% slower. In the profile FLIGHT.OVL+22541 6.9% → 1.7%, +22E3E 2.9% → none, the native 8.9% of the window (per instruction from a kept capture: about 1.57M instructions per 100 fields at about 5.7 cycle units each, spread evenly; the entry and dispatch 1.0%, the generated resolver 0.2%): a transcription of the x86 costs the 68030 what the translated code did |
| 13 | FLIGHT's scaled sprite row native (owner decision 2026-11-25, `annotations/hle.csv` `sprite_row`, a row with a continuation and an exit, `src/runtime/compute_sprite_row.s`, adapted from Secret Weapons of the Luftwaffe's `sprite_row`): FLIGHT.OVL+2368E..+2386A, one source row of +235FE: the packet loop (the packet bytes through the EMS guard once), the bounds, the walk setup and the walk loop, per span the RET plant and restore through the cell cache's bookkeeping and the generated cell walk called directly; the clipped row generated. Controls: `make t-sprite-row` (the original x86 under `tools/compute_oracle.py`, cells admitted, against the native linked against the generated cell walk under both EMS harness modes, the cell cache equal to the generated body's; synthetic rows and cells and the recorded m12 and m17 entries; every predecessor) and its 28 plants; t-compute-contract, t-compute-code-writes, t-irq-rows and their sabotage; host lockstep at m12 and m17 bypassed (m17: 14,754 interrupts, 7,213 OPL writes, 4 Sound Blaster blocks, 0 problems) against the flight references re-recorded under the new poll set; the Sound Blaster build. Arms: the tree with and without the row | m17 405,493,492 → 397,220,434 (−2.04%; generated −25,169,759, runtime +16,896,701; 27,014,883 and 25,426,424 guest instructions, 25,296,419 each outside +2368E..+2386D: the same workload; the row entered 5,279 times, none declined, 1,044 to the clipped row) | run medians 240, 240, 240 → 240, 240, 240 ms (no claim: the median stays at 12 fields); means 242.7, 244.4, 243.4 → 239.3, 239.3, 238.0 ms (window 716, 721, 718 → 706, 706, 702 fields), the ranges apart. In the profile FLIGHT.OVL+235FE 6.2% → 0.8%, the native 3.5%, the cell walk 1.2% → 1.2% (means of the three runs) |
| 13 | FLIGHT's vertex transform native (owner decision 2026-11-25, `annotations/hle.csv` `vertex_transform`, a row with a continuation, `src/runtime/compute_vertex.s`): FLIGHT.OVL+20D60..+20EA6, the routine at +20D5F between its PUSH BP and POP BP: per vertex three words, each a reference to an earlier vertex's cached products or multiplied by its matrix row, the products cached by slot, the sums plus the translation to three dwords; the same reads and writes in the original's order, the sums in registers, the input in the EMS frame through the EMS guard once. Controls: `make t-vertex-transform` (the original x86 under `tools/compute_oracle.py` against the native under both EMS harness modes; the recorded m12 and m17 entries and synthetic lists, references at odd slots and input over the caches included; decline cases) and its 21 plants; t-compute-contract, t-compute-code-writes, t-irq-rows and their sabotage; host lockstep at m12 and m17 bypassed (m17: 14,754 interrupts, 7,213 OPL writes, 4 Sound Blaster blocks, 0 problems) against the flight references re-recorded under the new poll set; the Sound Blaster build. Arms: the tree with and without the row | m17 397,220,434 → 389,510,355 (−1.94%; generated −18,745,173, runtime +11,035,094; 25,426,424 and 23,995,774 guest instructions, 23,993,889 each outside +20D60..+20EA8: the same workload; the row entered 1,885 times, none declined) | run medians 240, 240, 240 → 240, 240, 240 ms (no claim: the median stays at 12 fields); means 238.0, 240.3, 238.6 → 230.8, 231.2, 229.8 ms (window 702, 709, 704 → 681, 682, 678 fields), the ranges apart. In the profile FLIGHT.OVL+20D5F 3.42–3.45% → the native 1.35–1.36% |
| 13 | FLIGHT's edge projection native (owner decision 2026-11-25, `annotations/hle.csv` `edge_project`, a row with a continuation and exits, `src/runtime/compute_edges.s`): FLIGHT.OVL+21E61 to +2219E, the polygon's edge loop with the vertex projections +2185C and +218F3 and the divide +2867B inside: per edge its class bits, the projected endpoints cached by vertex, the span and the screen-bound classes; exits at its two other returns and before a vertex whose record or coordinates it declines to project (`+` exits: it runs past them otherwise, so the row's body and its dropped poll points cover the projection; `translator/compute.py`). Controls: `make t-edge-project` (the original x86 under `tools/compute_oracle.py`, now able to run an endpoint inside a loop through a given number of passes, against the native under both EMS harness modes; the recorded m12 and m17 entries from `tools/native_entries.py edgeproj FLIGHT.OVL+21E19 1,40,400,3000` and synthetic polygons, every class, the clamp, the rounding, the bounds and each exit; decline cases) and its 27 plants; t-compute-contract with a run-through exit case and its sabotage, t-compute-code-writes, t-irq-rows, t-span-walk and their sabotage; host lockstep at m12 and m17 bypassed (m12: 32,264 interrupts, 26,834 OPL writes, 6 Sound Blaster blocks; m17: 14,754, 7,213, 4; 0 problems) against the flight references re-recorded under the new poll set; the Sound Blaster build. Arms: the tree with and without the row | m17 389,510,355 → 382,678,487 (−1.75%; generated −38,971,761, runtime +32,139,894; 23,995,774 and 20,607,215 guest instructions, 19,746,752 and 19,746,753 outside the row's body with its callees: the same workload, the one an extra slice of a REP STOSW in the music driver, ADLIB_W.IMS+02372, an interrupt splitting it once more) | run medians 240, 240, 240 → 220, 220, 220 ms, the ranges apart; means 230.5, 231.5, 232.2 → 224.4, 223.7, 225.1 ms (window 680, 683, 685 → 662, 660, 664 fields). In run 1's profile FLIGHT.OVL+21E61 6.29%, +218F3 1.07%, +2185C 0.61% and +2867B 1.05% (all callers) → the native's symbols in the top 30 3.93% |
| 13 | FLIGHT's coverage scan native (owner decisions 2026-11-25, 2026-11-27 and 2026-11-28, `annotations/hle.csv` `coverage_scan`, excludes G, `src/runtime/compute_coverage.s`): FLIGHT.OVL+233B2 to its last RET at +235FD, the rectangle widened and clipped, the slot's tables, then per row the bytes below 40h remapped through DS:4EFAh and each run's ends recorded in the row's list, in the original's reads and writes and order (the remap table holds the rectangle's words); the first row's offset from the table at CS:AA40h, each next one the last plus the width. Declined before any write: TF or DF, DS other than SS, the slots full, a rectangle clipped empty, the rows past 17F4h, and a buffer or lists segment out of range, meeting the words the native holds or meeting the music driver's DOS memory block (class G). Controls: `make t-coverage-scan` (the original x86 under `tools/compute_oracle.py` against the native under both EMS harness modes; the recorded m12 and m17 entries from `tools/native_entries.py coverscan FLIGHT.OVL+23375 1,30,300,1500` and synthetic scenes: dense runs, the remap through the rectangle's words, clips, list blocks and the allocator's cap, the rows to 17F4h, a row's offsets past FFFFh with a width other than the table's; the declines, the rows to 17F5h, a buffer below CS + 1000h alone, a buffer meeting DS:4F10h but not CEE0h and lists meeting CEE0h alone with DS moved among them; 82 runs) and its 34 plants; t-compute-contract, t-irq-rows, t-span-walk and their sabotage; host lockstep at m12 and m17 bypassed (m12: 32,264 interrupts, 26,834 OPL writes, 6 Sound Blaster blocks; m17: 14,782, 7,238, 4; 0 problems) against the flight references re-recorded under the new poll set; the Sound Blaster build. Arms: the tree with and without the row | m17 382,678,487 → 373,671,675 (−2.35%; generated −13,750,149, runtime +4,743,337; 20,607,215 and 19,614,723 guest instructions; the row entered 448 times, 227 taken, 221 clipped empty and declined). Outside the row's body the labels' executions differ by 767 of 19.6M (19,609,026 and 19,609,793; 105,732 model cycles), in the starfield and the music driver: the re-recorded references' interrupts at the new poll points (INFERRED) | run medians 220, 220, 220 → 220, 220, 220 ms; means 225.1, 223.4, 224.7 → 219.3, 218.6, 219.7 ms (window 664, 659, 663 → 647, 645, 648 fields): no median gain, the means 2.3% faster. In run 1's profile FLIGHT.OVL+233B2 3.45% → the native's `cv_remap` 0.45%, its other symbols outside the top 30 |
| 13 | FLIGHT's starfield native (owner decision 2026-11-25, `annotations/hle.csv` `starfield`, `src/runtime/compute_stars.s`): FLIGHT.OVL+1B0CF to its continuation at +1B79E, the hash table cleared, the star lists swapped, three passes of the grid, each star projected, drawn, hashed and listed, then last frame's stars not drawn again erased, in the original's reads, writes and order. Declined before any write: TF or DF, DS above 9000h or below CS + 1000h, a step other than 1, 2, 4, 8 or 16, ES other than A000h, the new list past FFFFh at its longest, or a list store the generated code hooks for the cell cache. Controls: `make t-starfield` (the original x86 under `tools/compute_oracle.py` against the native under both EMS harness modes; the recorded m12 and m17 entries and synthetic scenes; 114 runs) and its 45 plants; t-compute-contract, t-compute-code-writes, t-irq-rows and their sabotage; host lockstep from boot at m12 and m17 (m12: 32,264 interrupts, 26,834 OPL writes, 6 Sound Blaster blocks; m17: 14,782, 7,238, 4; 0 problems) against the flight references re-recorded under the new poll set; the Sound Blaster build. Arms: the tree with and without the row | m17 370,113,961 → 367,156,980 (−0.80%; generated −16,026,590, runtime +13,069,610; 19,614,723 and 17,877,209 guest instructions) | run medians 200, 200, 220 → 200, 200, 200 ms; means 206.8, 206.4, 210.2 → 206.8, 208.1, 205.4 ms (window 610, 609, 620 → 610, 614, 606 fields): no gain. In the runs' profiles FLIGHT.OVL+1B0C8 2.93, 2.93, 3.27% → the native's `sf_inner` 1.00% |
| 13 | The intro's sprite draw native (owner, 2026-12-01; `annotations/hle.csv` `sprite_draw`, `src/runtime/compute_sprite.s`): FRONTEND 1B58:000D to its RETF at +174D9, the sprite drawn unclipped in the original's order, the sprite through the EMS guard one frame page at a time; a line whose destination span leaves its window continues at the line loop's head +17482 (d7 2), a control past its line's bytes at the control loop's head +174AC (d7 3), the stack words the original's; DF or TF, the stack out of range, the destination meeting the driver's DS (class G), the stack words or a low source's window decline before any write. Controls: `make t-sprite-draw` (the original x86 under `tools/compute_oracle.py` against the native on the recorded intro entries from `tools/native_entries.py` at 1, 20, 100 and 400 and synthetic and decline cases, 104 runs) and its 16 plants; t-compute-contract, t-irq-rows and their sabotage; host lockstep at m01 and over the intro (m02i: 105,502 interrupts, 105,659 OPL writes, 44 Sound Blaster blocks, 0 problems) against the intro references re-recorded under the new poll set; the Sound Blaster build. Arms: the tree with and without the row | not run: the row is FRONTEND's, outside m17's window | not run (as the meter). The logo zoom (`--scene zoom`): run medians 160, 160, 160 → 120, 120, 120 ms; means 149.7, 149.7, 151.0 → 120.0, 120.0, 120.0 ms (window 217, 217, 219 → 174, 174, 174 fields); in run 1's profile FRONTEND+1746D 29.28% → `rt_hle_sprite_draw` 7.06% |
| 13 | The bitmap zoomer's draw native (owner, 2026-12-01; `annotations/hle.csv` `zoom_draw`, `src/runtime/compute_sprite.s`): FRONTEND 1A9F:0172 to its RETF at +16A56, the sprite drawn through the zoomer's column and row tables in its code segment (CS:0274h to 088Bh), each line once per its row's count and each pixel as many times as its column's count, in the original's order, the source through the EMS guard and re-read for each repeat; a line whose table reads, controls or repeats' extent fail continues at the line loop's head +16A4A (d7 2); DF or TF, DS not DGROUP, the frame or the stack out of range, the destination meeting the driver's DS (class G), the tables or the stack words, or a low source's window decline before any write. Controls: `make t-zoom-draw` (the original x86 under `tools/compute_oracle.py` against the native on the recorded intro entries from `tools/native_entries.py` at 1, 10 and 30 and synthetic sprites and tables, the exits and decline cases, 96 runs) and its 20 plants; t-compute-contract, t-irq-rows and their sabotage, t-sprite-decode and t-sprite-draw; host lockstep at m01 and over the intro (m02i: 105,456 interrupts, 105,745 OPL writes, 44 Sound Blaster blocks, 0 problems) against the intro references re-recorded under the new poll set; the Sound Blaster build. Arms: the tree with and without the row | not run: the row is FRONTEND's, outside m17's window | not run (as the meter). The logo zoom (`--scene zoom`): run medians 120, 120, 120 → 100, 100, 100 ms; means 120.0, 120.0, 120.0 → 101.4, 101.4, 98.6 ms (window 174, 174, 174 → 147, 147, 143 fields), against the DOS reference's 103 ms; in run 1's profile FRONTEND+168D0 26.41% → 0.73% (the table build), `rt_hle_zoom_draw` 15.81% |
| 13 | The cell operand patcher's store hooks skipped over a dropped cache (D16, `translator/smc.py`, `lower.code_store`): a CS store into a covered region whose source is neither an immediate nor a register (the patcher's `mov cs:[si],dx` at FLIGHT.OVL+24927..+249F0) tests `_walk_plant` and skips its hook while the cache is dropped, which the hook could not change; nine sites. Controls: `make test-blocks` (14,171 blocks, 0 mismatches), the sabotage `CS store skips its hook over a valid cache`; m17 in lockstep, its references re-recorded for the FRONTEND rows | m17 367,373,925 → 363,177,316 model cycles (−1.14%), the cell walk −4,133,880 and the generated code −62,729; both arms 17,877,485 guest instructions, 0 problems | not run: under 5%, the meter decides |
| 13 | FLIGHT's cell operand patcher native (owner decision 2026-11-25, `annotations/hle.csv` `cell_patch`, `src/runtime/compute_sprite_row.s`): FLIGHT.OVL+24927 to its RETs at +249F0 and +24A4E, per MOV cell of the scaled sprite's run its destination word from the point list, the screen rows' offsets at CS:AA40h and the orientation words, stored in the original's order, each store followed by the cell cache's store hook while the cache is not dropped (`smc_walk_wb` on both bytes, as `lower.code_store`); TF, DS above 9000h or below CS + 1000h, a cell count of 0, a cell word outside the cells or the point list past FFFFh decline before any write. Controls: `make t-cell-patch` (the original x86 under `tools/compute_oracle.py`, cells admitted, against the native linked against the generated cell cache under both EMS harness modes from six cache states, the cache equal to the generated body's; the recorded m12 and m17 entries and synthetic and decline cases; every predecessor; 736 runs direct) and its 26 plants; gen-check; host lockstep at m12 (32,262 interrupts, 26,558 OPL writes, 0 problems) and m17 (the meter) against the flight references re-recorded under the new poll set. Arms: the hook skip's tree (step 13) with and without the row | m17 363,174,364 → 360,344,280 (−0.78%; generated −5,607,751, runtime +2,912,001, the walk −134,335; 17,877,485 and 17,079,132 guest instructions, the difference the patcher's own, 797,622 → 272 executed in its labels; 0 problems) | not run: under 5%, the meter decides |
| 13 | The music driver's OPL write waits native (owner decision 2026-12-03, `annotations/hle.csv` `opl_wait`, four rows with continuations, `src/runtime/compute_opl.s`): the LOOPs at ADLIB_W.IMS+04BE6, +04BF0, +04C0C and +04C16 after the driver's index and data port writes, CX left 0 at once (no flag changes, the delay's read before the LOOP generated: it is in the IRQ0 footprint); TF or DS above 9000h decline. The delays the driver calibrated are 1 in every recorded DOS entry ([442h] and [444h], MEASURED) and larger on the Amiga (the fire profile's +04BF0 0.79%). Controls: `make t-opl-wait` (the original x86 under `tools/compute_oracle.py` against the native on the recorded m12 and m17 entries of the cached writes and the intro's of the uncached ones, counts 0, 1, 2, FFFFh and the calibrated delays with every status flag set and clear, and decline cases; 148 runs) and its 7 plants; t-compute-contract, t-compute-code-writes, t-irq-rows and their sabotage; host lockstep at m12 (32,155 ticks, 0 problems) and m17 (the meter) against the flight references re-recorded under the new poll set; the Sound Blaster build. Arms: the tree with and without the rows | m17 360,344,280 → 360,636,687 (+0.08%; generated +237,986, runtime +54,422; 17,079,132 and 17,080,135 guest instructions, 14,759 and 14,765 interrupts: not the same workload, no claim; the driver's write routine +04BCB..+04C26 387,161 → 380,741 and the native 54,131: at a delay of 1 the hook costs what the LOOP did) | The fire scene (`--scene fire`, three runs per arm): medians 100, 100, 100 → 100, 100, 100 ms; means 94.6, 94.2, 95.6 → 96.9, 93.6, 92.5 ms (window 279, 278, 282 → 286, 276, 273 fields): the ranges overlap, no claim. In the profiles ADLIB_W.IMS 5.97, 5.60, 5.74% → 5.07, 4.93, 5.05% (442,964, 415,160, 425,360 → 369,112, 359,716, 367,760 guest instructions) |
| 13 | FLIGHT's proximity test native (owner decision 2026-12-03, `annotations/hle.csv` `proximity`, a row with a continuation and an exit, `src/runtime/compute_proximity.s`): FLIGHT.OVL+06D44 after the frame of +06D3C to +06D81 (no contact) and the exit +06FBB (contact), the distance estimate +08988 and the size helpers XWING.EXE 0141:24DA and 0141:24F8 inside: the original's reads and writes, its registers and flags at each endpoint and its calls' words below SP; the frame window's walk over the variables skipped when it lies above them all (every recorded entry: BP F294h, F2ACh). In m17 every one of the 3,151 calls passes the first stage and runs the second (16 contacts; MEASURED, the meter's label counts), so the native's cost is the routine's arithmetic. Controls: `make t-proximity` (the original x86 under `tools/compute_oracle.py` against the native under both EMS harness modes on the recorded m13 and m17 entries and synthetic positions, sizes and frames, and decline cases; 506 runs) and its 26 plants; t-compute-contract, t-compute-code-writes, t-irq-rows and their sabotage; gen-check; host lockstep at m12 (0 problems) and m17 (the meter) against the flight references re-recorded under the new poll set; the Sound Blaster build. Arms: the OPL waits' tree with and without the row | m17 360,636,687 → 360,615,623 (−0.006%; generated −8,103,424, runtime +8,082,360; 17,080,135 and 16,326,954 guest instructions, 14,765 interrupts and 7,241 OPL writes in both; +06D3C..+06FBB with +08988 8,026,150 → 1,066,119 generated and `rt_hle_proximity` 6,035,488) | The fire scene (`--scene fire`, three runs per arm): medians 100, 100, 100 → 100, 100, 100 ms; means 96.9, 93.6, 92.5 → 96.9, 96.9, 95.6 ms (window 286, 276, 273 → 286, 286, 282 fields): no gain. In the profiles FLIGHT.OVL+06D3C 7.89–8.05% and +08988 2.59–2.65% → +06D3C 0.87% and `rt_hle_proximity` 7.66–7.68%. Its working values in registers (owner rule 2026-12-05; the checks' BX, type, class, ES and DI kept for the second stage, BP from the frame pointer, no memory temporaries), the fire scene, one run per arm (`tools/perf_film.py --scene fire --keep-capture`, `tools/profile_tree.py`): `rt_hle_proximity` inclusive 2,280 → 2,143 cycle units per call (5,221 and 5,377 calls; −6.0%), medians 120 → 120 ms, means 123.4 → 122.4 ms. A first form that read the object's bytes, ES and DI again at each use measured 2,322 (5,229 calls): the two extra multiplies and address computations per call outweighed the stores they replaced |
| 14 | The Amiga platform's costs in the film's profile: the copper palette rebuilt only over the DAC entries that changed since that list's last build (`src/platform/amiga/palette_copper.c`), a DAC write of the levels already held leaving both lists' palettes valid; the FM loop cache's lookup through a key index instead of a scan of its 64 slots (`fm_paula.c`, `bucket_of`); the C2P routine in the first hunk, where the profile names it, and given a chunky modulo, so a run of rows with the same columns is one call (`c2p1x1_8_c5_bm.s`, `XWing::finishDisplayUpdate`). Controls: `make t-palette-copper` (the update against a model of the full build, 76 updates, two lists and one behind by every change) and its 10 plants; the FM re-hoster's renders of the four FM references byte-identical before and after (`build/tools/fm_check`, WAVs and reports), `make gates-audio` and `t-fm-cache` with two index plants; `make t-c2p` (the routine with the modulo in one call against the routine before it called once per row, on the Unicorn 68020 core: 195 rectangles, every width, a chunky buffer wider than the BitMap, registers and stack) and its 6 plants; the Amiga build. C2P calls and pixels over the window from a GDB breakpoint at `c2p1x1_8_c5_bm` summing d0 × d1 (a copy of `amiga/perf_film.gdb` with `--no-profile`): 13,218 calls, 13,270 rows, 1,672,288 pixels → 8,591 calls, 13,344 rows, 1,683,296 pixels over 60 frames. Arms: the coverage scan's tree with and without these | platform only (no generated code or runtime change) | run medians 220, 220, 220 → 220, 220, 220 ms; means 219.0, 219.0, 219.3 → 212.2, 211.5, 211.2 ms (window 646, 646, 647 → 626, 624, 623 fields): no median gain, the means 3.4% faster. In run 1's profile the palette (`setPalette24Bit` 1.33%, `buildPalette` 1.06%, `Palette24Bit::update` 0.60%, `plat_palette` 0.41%) → `palette_copper` 0.54%; `loop_for` 1.11% → 0.84%; C2P, "outside first hunk" before (6.06% with the section moved alone, 5.82% with the merged runs) |
| 14 | The C2P from the guest's window, no copy (`src/platform/amiga/c2p_vga_030.s`): Kalms' public-domain `c2p1x1_8_c5_030_2` (two passes through a Fast RAM buffer), adapted to read the reversed window downwards in place, both byte-position bits complemented by register exchanges in both passes; a full-width run of rows is one kernel call. The runtime's copy of each present's rectangles into a guest-order frame (`src/runtime/video.c`) is gone: `plat_present` takes the window. Controls: `make t-c2p-vga` (the routine on the Unicorn 68020 core against a planar model: 195 rectangles, every width, the window's last row, registers and stack) and its 6 plants; on the Amiga, `tools/c2p_bench.py record`'s check (four of the film's converted bitmaps equal the guest window, every pixel); host lockstep at m12 and m17 resumed from saves remade under the new runtime; the Amiga build. The bench (`tools/c2p_bench.py run` on the film's recorded workload, 60 presents, 8,594 conversions, 1,700,224 pixels over 60 frames; five passes each, spread under 0.1%): the copy and `c2p1x1_8_c5_bm` 14.08 ms a frame, the copy and the unmodified 030 kernel through AmigaXDev's adapter 12.37 ms, `c2p_vga_030` 11.47 ms; a full screen 23.90, 24.48, 17.59 ms. Arms: the previous step's tree with and without the change | platform and runtime present only (no generated code change) | run medians 220, 220, 220, 220 → 220, 220, 200 ms; means 211.9, 212.5, 211.9, 211.9 → 208.1, 207.5, 208.5 ms (window 625, 627, 625, 625 → 614, 612, 615 fields; the last of the four before-runs in the same session): the means 1.9% faster, the ranges apart. In the profile `c2p1x1_8_c5_bm` 5.91% and the copy (`present`) 0.73% → `c2p_vga_030` 4.99–5.11%, the copy none |
| 16 | The intro's sprite decoder native in one pass (owner, 2026-12-01; `annotations/hle.csv` `sprite_decode`, `src/runtime/compute_sprite.s`): each line checked before its first write, a line whose destination span, scratch-buffer fit or scratch read fails ending the native at the line loop's head +1750C (d7 3), a control past its drawn line's bytes at the control loop's head +17591 (d7 4), the registers there replayed from that line's or control's start and the stack words the original's there; a failure in the first line or a skipped one declines. Controls: `make t-sprite-decode` (156 runs: as step 13's, and the exits at the two loop heads after each kind of line, the original run to that visit of the head) and its 18 plants; `t-compute-contract`, `t-irq-rows` and their sabotage; host lockstep at m01 and over the intro (m02i: 105,481 interrupts, 105,891 OPL writes, 44 Sound Blaster blocks, 0 problems); the Sound Blaster build. Arms: the starfield's tree (step 13) with and without the change | not run: the row is FRONTEND's, outside m17's window | The intro (`--scene intro`, three runs per arm; the second arm's run 3 rerun after the emulator stopped in Kickstart at boot): medians 120, 120, 120 → 100, 100, 100 ms; means 120.0, 120.0, 120.7 → 103.4, 104.1, 103.4 ms (window 174, 174, 175 → 150, 151, 150 fields); in run 1's profile `rt_hle_sprite_decode` 40.1% → 26.7%, `fill`, `mb` and `copy` 3.29%, 3.07%, 2.80% → 4.15%, 3.96%, 3.70% |
| 17 | Sound Blaster blocks kept in Chip RAM (owner, 2026-12-02; `src/platform/amiga/sb_cache.c`, `Audio.cpp`, [translator design](translator-design.md), Speech: play): a block converted a long at a time (one unaligned Fast read, the bytes reversed and their top bits flipped, one Chip write) into a 512 KiB Chip cache keyed by its linear address and length and a 64-bit check of its guest bytes, and played from there while its bytes stay; the two 64 KiB Chip blocks the fallback when that much Chip is not free. Controls: `make t-sb-cache` (synthetic guest bytes: the conversion against the byte loop at every start modulo 4 and lengths 1 to 65,536, hits, a byte changed in any part of a block, the latched block kept, LRU, a random run of 3,000 blocks) and its 9 plants; the Amiga build; `--scene speech` on both arms (the block plays two fields on, no stop). Arms: the tree at `c0958bb` with and without the change | platform only (no generated code or runtime change) | The intro's first block of at least 1,000 bytes (`--scene speech`, 81591h, 24,519 bytes, a miss in the cache): `amiga_audio_sb_block` 62,982 → 23,634 colour clocks, 17,756.9 → 6,663.3 µs (724 → 272 ns a byte), entry to return, interrupts included; the first arm's call spans a field boundary and so holds that field's vertical-blank work, the second's none (one run each). In the 2 fields after, `Audio::service` 0.09% in both and `sb_field` outside the top 30. No pinned reference window starts a block twice (m12 6, m14 9, m17 4 blocks, all different), so the hit path's cost, the check's Fast reads without the Chip writes, is not measured in the game (INFERRED: below the miss) |
| 18 | The DSP's write status busy on every second read (`src/runtime/ports.c`, [translator design](translator-design.md)): 22Ch always answered ready, so CT-VOICE's pause (`ADLIB_W.IMS+055DD`), which waits for a busy read before its D0h, read the port 65,535 times whenever a clip cut into another; the reference card's reads alternate (`dsp-status.csv`). Controls: host lockstep to m01 (`tests/host_run.py`, 1,404,004 services and 97 status reads equal, 22Ch's bit 7 a timing difference); the Amiga build. Arms: the tree at `510da1c` with and without the change, `tools/perf_film.py --scene laser` (one run each) | runtime only (no generated code change) | The intro's laser fire after the TIE fighters' pass, 30 frames from the third start of its 12,540-byte sample: median 140 → 120 ms, mean 207.6 → 129.7 ms, range 120–680 → 120–160 ms, 301 → 188 fields; intervals [7, 7, 7, 32, 7, 7, 34, 13, …, 6, 31, 19, 6, 7, 12, 18, 6] → 6 to 8 fields. In the 100-field profile after the window `ADLIB_W.IMS+055DD` 7.10% (14.37% at the window's start) and the port reads (`rt_port_in` 10.39%, `port_in` 3.45%, `plat_dsp_status` 0.80%) → outside the top 30 |
| 19 | The file read-ahead at 8 KiB, the file's end remembered (`src/audio/file_buffer.c`, [translator design](translator-design.md), Sound during disk I/O): a raw read that comes back short marks the end, and reads there return with no I/O window; the size from `tools/file_buffer_sweep.py`, which replays a reference's own opens, creations, reads, seeks, writes and closes through `file_buffer.c` built at each size on the host (every read's count and every seek's position checked against the reference). Over the m17 reference `sbhostb-20261202-113156` (6,078 reads, 299 seeks; 3,373 reads of 0 bytes, 3,368 of them INPUT.SPL's in one burst before the film), the read and seek windows without the mark, those at the end aside (unbuffered 3,004): 1 KiB 1,652, 2 KiB 1,025, 4 KiB 697, 8 KiB 525, 16 KiB 445, 32 KiB 405 (52, 76, 89, 95, 98 and 100% of 32 KiB's saving); bytes read beyond those used 4.7, 13.2, 27.2, 53.7, 100.6, 172.2%; at most two buffers held. With the mark: 1,634, 998, 665, 494, 412, 370 windows in all, none at the end. Controls: `make t-file-buffer` (reads past the end after a buffered and a direct read, no raw call) and `t-sab-file-buffer` (15 plants, all caught); the sweep's checks; the Amiga build. Arms: the tree at `ab0527f` with and without the change, `tools/perf_film.py --scene film --no-profile` (one run each, in parallel) | platform only | Fields in I/O windows from the start to the film's mark 71 → 71 (`SB_COUNT`; FS-UAE's host-directory drive, where a window is far shorter than a field); film frames median 200 → 200 ms, mean 203.1 → 202.4 ms, mark at field 6,856 → 6,862: no time change measured, the DOS calls 3,898 → 494 read and seek windows (the sweep) and the buffer a quarter of the memory |
| 20 | FLIGHT's scanline walk with its surface resolver in registers (`annotations/hle.csv` `span_walk`, `src/runtime/compute_walk.s`): SI and BP as host pointers against the lists' host ends, X [2F22h] and the top surface [2F38h] in d4 and d5 through the line, the background's driver-block check cached per background and MCB bytes; the resolver (+22F2C, +22F81) native up to its plane test (+231B8, the row's stop), its five call sites run-through exits: each a checkpoint (registers, SP, [2F36h], [2F3Dh], the four stack words below SP, a log of its writes) that the plane test undoes and leaves at. Controls: `make t-span-walk` (418 runs: the recorded chains and synthetic lines whose plane tests leave at each of the five exits) and its 21 plants; host lockstep at m12 and m17 bypassed against the references re-recorded under the new poll set (`make gen` dropped ten points, all in the resolver); the Sound Blaster build. Arms: the walk at `fa58d74` and this, the film fixture (`tools/perf_film.py --scene film --keep-capture`, 68030 model) | not metered; per label from the kept captures (`tools/native_cost.py`): the native 11.24% of the capture plus the generated resolver 0.18% → 10.61% and 0.00%; the entry label 1.33% → 0.71% | median 200 → 200 ms; mean 200.7 → 197.3 ms; window 592 → 582 fields (mark at field 6,129 both) |
| 21 | FLIGHT's line loop in the walk's native (`annotations/hle.csv` `span_walk` from FLIGHT.OVL+2259F to the frame's end at +225A9, `src/runtime/compute_walk.s`; the `span_sort4` and `span_sort3` rows folded in, their sort `src/runtime/compute_spans.s` called at +2269C and +2274E): per line the edges starting on it listed from their chunks, the line's edge list filtered and the new ones appended, the surfaces' records aged and merged, both sorted, then the walk, and +22DDC's jump to the next line inside the native: one entry a frame instead of three a line; the lists through host pointers, their ends declined at the entry and kept by loud stops; the sort's keys checked once a call when ES's window is apart from the records. The dispatch of a row with 30 or more resumes a word branch (`translator/compute.py`). Controls: `make t-span-walk` (424 runs: the recorded m12 and m17 line heads and the line loop's heads after them chained to the frame's end, each frame cut to 12 lines by its line count, synthetic lines, equal keys as a line's last events, the INT 3 at +22614, the declines) and its 36 plants; `t-compute-contract` and its sabotage; host lockstep at m12 and m17 bypassed against the references re-recorded under the new poll set; the Sound Blaster build. Arms: the walk at `f4dfdf7` and this, the film fixture (`tools/perf_film.py --scene film --keep-capture`, 68030 model) | not metered; per label from the kept captures (`tools/native_cost.py`): the walk's native 10.61% of the capture, the generated line loop (FLT_2259F..FLT_2277E) 1.70% and the sorts 1.92% -> the native 11.28% (the line loop's labels 1.57%), the generated loop 0.00% and the sort 1.64%; the walk's entry 0.71% -> 0.00% | median 200 -> 200 ms; mean 196.6 -> 193.2 ms; window 580 -> 570 fields |
| 22 | FLIGHT's scaled sprite row's packet loop in registers (`annotations/hle.csv` `sprite_row`, `src/runtime/compute_sprite_row.s`): the packet bytes walked by a host pointer, the span end's fraction [4987h] and the packet count [499Ah] in registers and stored once after the loop, packet bytes meeting them declined. Not taken, measured on the same arms: the walk loop storing a span from the cell cache's records (no RET plant and restore, segment reload or walk call), the native 1.66% -> 1.83% of the capture and the cell walk 0.69% -> 0.52%, together 2.35% both; about 40% of spans still took the plant and walk (the walk decodes cells only up to the planted RET, and the cell patcher's stores drop the cache each sprite: the walk's decode 0.15% -> 0.18%), and on the rest its checks cost what they saved. Controls: `make t-sprite-row` (211 generated cases, 542 original and guard cases through each of 7 predecessors; new: runs of consecutive destinations and one wrapping at 16 bits, packet bytes meeting and beside [4987h]..[499Bh]) and its 34 plants; host lockstep at m12 and m17 bypassed on a host image of this change; the Sound Blaster build. Arms: the walk at `76e5344` and this, the film fixture (`tools/perf_film.py --scene film --keep-capture`, 68030 model) | not metered; per label (`tools/native_cost.py`): the native 1.66% -> 1.68% of the capture, its packet loop 0.39% -> 0.36%, the cell walk 0.69% -> 0.71% | median 200 -> 180 ms; mean 193.2 -> 192.9 ms; window 570 -> 569 fields: no gain |
| 23 | FLIGHT's file loader's byte loop in registers (owner rule 2026-12-05; `annotations/hle.csv` `getc_loop`, `src/runtime/compute_getc.s`): the count and the run length 32-bit, BP, CS and the last byte in registers, the stream, [DC80h] and [DC82h] read again where used, the ranges' table on the stack; no memory temporaries. Controls: `make t-getc-loop` (110 runs) and its 29 plants; host lockstep at m12 from boot. Arms: HEAD `556c82d` and the change, `tools/perf_film.py --scene fire --mark 9300 --frames 0` (the 100 fields from field 9,300, inside the flight's load; `--mark` added for it) and `tools/profile_tree.py`, one run per arm: `rt_hle_getc_loop` inclusive 5,568 → 5,312 cycle units per call (399 calls both; −4.6%) |
| 24 | FLIGHT's object scan native (owner decision 2026-12-03, `annotations/hle.csv` `object_scan`, a row with a continuation, an exit and an entry, `src/runtime/compute_objscan.s`): FLIGHT.OVL+06B1D to its endpoints +06B39 (the table done) and +06C44 (a match, its position words copied), re-entered at +06B54; the whole scan with its filters and the match's copies in one entry, unlike the loop-only native measured and not taken below, whose per-entry cost outweighed its passes. The index, the record's host pointer, the limit and the filters' operands in registers. Controls: `make t-object-scan` (the original x86 under `tools/compute_oracle.py` on the recorded m14 and m17 entries, synthetic tables and decline cases, 592 runs) and its 25 plants; host lockstep to m14 and m17 from boot. Arms: `d21dea7` and the change, `tools/perf_film.py --scene fire` and `tools/profile_tree.py`, one run per arm: +06344 inclusive 1,037,401 → 986,506 cycle units per call (19 calls both; −4.9%), its self 6.34% → 3.25% of the capture and `rt_hle_object_scan` 2.08% (3,956 calls, 530 per call); medians 120 → 120 ms, means 123.1 → 124.7 ms |
| 25 | FLIGHT's span emitter's append in registers (`annotations/hle.csv` `span_walk`, `src/runtime/compute_walk.s`, +22F02): the output entry's colour byte at DI + 1 indexed from its count's index by a word `subq`, FFFFh wrapping to 0000h, in place of a second index. Controls: `make t-span-walk` (426 runs, a new case: the first line drawn again on the spans it wrote, the input list's end inside them) and its 41 plants; host lockstep at m17 from its flight-start save. Arms: `30ddf8f` and the change, `tools/perf_film.py` (the film) with `--keep-capture` and `tools/profile_report.py --top 400`, one run per arm and a second of the base: +22F02 0.45% → 0.39% of the 100-field capture, the emitter's labels (+22DDF to +22F1F) 2.44% → 2.42%; windows 558, 567 → 567 fields, medians 180 → 180 ms; `tools/cost_meter.py` m17 345,347,356 → 345,205,655 model cycles (−0.04%). Measured and not taken: the emitter's input list through a host pointer as well (each entry's word and colour read from it, its step and wrap tested on it): its merge labels 1.04% → 1.11% and 1.09% in two forms, the entry read twice where the base reads it once and compares in registers, no data register free for a copy; the model scored it −0.12% (its bytes weigh less than the 68030's cost of a 16-bit displacement with an index, the full extension format, in one form: the top colour 0.29% → 0.31%) |
| 26 | FLIGHT's edge projection as 68k code (owner rule 2026-12-05; `annotations/hle.csv` `edge_project`, `src/runtime/compute_edges.s`): the records through host pointers, their dwords as native longs (an edge's z and x spans one subtraction each, its two records in a0 and a1 with ES's base kept aside to the exit; a vertex's x, y and z read before any store, as the record check allows), the projections on longs with the divide inline and no saves, the record check on DS-offset limits computed at the entry; the endpoints' registers, flags and memory the original's. Controls: `make t-edge-project` (78 runs, the segment bases now checked at every endpoint: plain, or on the EMS store in its mode) and its 30 plants (new: the sign applied before y's scale, the x span from y, ES's base not restored); host lockstep at m17 from its flight-start save. Arms: `e6d1dd3` and the change, `tools/perf_film.py` (the film) `--keep-capture`, `tools/profile_report.py --top 400`, one run each: the native's labels 8.11% → 6.27% of the 100-field capture; window 569 → 557 fields (the base's earlier runs 558, 567, 567), medians 200 → 180 ms; `tools/cost_meter.py` m17 345,205,655 → 336,381,511 model cycles (−2.56%; its labels 31,801,330 → 22,977,186) |
| 27 | Measured and not taken: FLIGHT's scanline walk's line's rest (+22CCB..+22D2F) and the span emitter it calls as 68k code on registers (`span_walk`, `src/runtime/compute_walk.s`): the run stream and both span lists through host pointers, the run phase as the code's position, the span's start and end, the width and the line's colour in registers, conditions at each line's entry (ES and DS apart, the stack's, the background's and the colour's bytes apart from what is held, no 16-bit wrap, both cursors in the span lists' ring) and the guest's words written back at its end; in a second form the frame's conditions cached on the words they depend on (the memory's base, SS:SP, ES, DS, the background, the ring's ends). Controls: `make t-span-walk` and its plants, 31 new for the register path, all passing on the first form. Arms: `ad3b7de` and each form, `tools/perf_film.py --scene sim --keep-capture` (68030 model) and `tools/profile_report.py --top 600`, one run each: the region's labels (+22CCB to +22F1F, the fills, copies and marks, and the new ones) 5.54% → 6.76% of the 100-field capture, cached 6.16%; the emitter's calls 2.65% → 1.84%, but a line's entry and exit cost 2.77% (2.08% cached: the line's own checks, the colour, the pointers, the saves and the write-back, spread over some 110 instructions, no one above 0.1%) against 2.13% for the original's whole loop, whose few turns a line (about ten instructions each) leave nothing to amortize them over; windows 229 and 237 fields (the base 222, 233), medians 80 → 80 ms. With step 25's emitter-only cursor (a call walks one or two entries), state held for a line or a call does not pay: it pays only when it is held across the frame's lines and the event loop's emitter calls, set up once an entry | | |
| 28 | Measured and not taken: FLIGHT's scaled sprite row's clipped loop (+237CF..+23869) as a second loop in the `sprite_row` native (`src/runtime/compute_sprite_row.s`), the row's resumes its return and both loop heads: per span the colour skip, the start clamped to [4ADAh] and past [4ADCh] skipped, the start and end cells checked against the cells (outside them the loop leaves to the generated code), the segment and BX pushed, the end clamped, the RET planted, the cell walk called and the plant restored, as the walk loop does. Controls: `make t-sprite-row` with new synthetic clipped cases (bounds below 0, near, skipped, outside, cells at negative indices, VRAM and EMS destinations) and 25 new plants, passing. Arms: `76476c3` and this, `tools/perf_film.py --scene nebula --keep-capture` (68030 model), one run each, per label (`tools/native_cost.py`, `tools/profile_report.py --top 400`): the generated clipped loop 2.78% of the 62-field capture → 0.00%, the native's clipped loop 2.71% (`cl_head` 2.02%, spread over some 50 instructions a span, none above 0.11%), the walk loop's `sr_head` 1.76% → 2.06% and `sr_*` 6.88% → 7.24%, the cell walk +24A4F 3.40% → 3.32%: together 13.06% → 13.27%, about 0.2 points worse. The span's work is the bound and cell checks, the push and pop, the plant and the walk call, which the generated code already did at about one 68k instruction per guest instruction; nothing in the loop is redundant enough to remove without changing the cell walk's contract. The walk loop's rise is INFERRED to be code placement (its instructions unchanged) | | |
| 29 | FLIGHT's scaled sprite row's spans over MOV cells stored from the cells' bytes (`annotations/hle.csv` `sprite_row`, `src/runtime/compute_sprite_row.s` `sr_cells`; owner decision 2026-12-09, `docs/design.md` "A native's cell runs from their bytes"): where the row segment is 32D4h..9000h and DX to the RET's cell is whole cells, per cell its bytes matched as MOV [BX+w],AL by one long read and AL stored at DS:(BX + w), the call's return word written and checked and PUSH DS, with no RET plant, restore, segment load or walk call; any other cell, or the return word changed, runs the span by the plant and the walk. Controls: `make t-sprite-row` (the cells' writes a subset of the original's, the cell cache as `docs/design.md` states; new: spans ending inside a cell, and the switch row with its near spans in C000h, walked, so the cache is warm when a window reaching the cells is loaded) and its 9 new plants (not planted: the end before DX and AH from CS:[DI], equal on every input: the cells run on to a non-MOV cell as the original does, and AH is dead after a span); host lockstep at m12 and m17 resumed on a host image of this change; the Sound Blaster build. Arms: `988041f` and this, `tools/perf_film.py --scene nebula --keep-capture` (68030 model), one run each | per label (`tools/native_cost.py`, `profile.txt`): the native 7.47% → 6.71% of the 62-field capture (`sr_ds`, the call and the restore, 2.03% → 0.02%; the direct path's labels 1.63%), the cell walk +24A4F 3.38% → 0.48%: together 10.85% → 7.19%; +235FE's calls in the window 129 → 142, the draw (+235FE, the native and the walk) 0.122% → 0.087% of the capture a call | |
| 30 | Measured and not taken: step 28's clipped loop as native code with step 29's spans stored from the cells' bytes, the cell run shared by both loops (`src/runtime/compute_sprite_row.s`). Controls: `make t-sprite-row` passing; host lockstep at m12 and m17 resumed on a host image of this change. Arms: `9ff86f9` and this, `tools/perf_film.py --scene nebula --keep-capture` (68030 model), one run each, per label (`tools/native_cost.py`, `tools/profile_report.py --top 400`): +235FE's generated self, the clipped loop in it, 5.14% → 2.15% of the 62-field capture, the cell walk 0.48% → 0.08%, the native 6.71% → 10.80% (the clipped loop's labels 3.72%, `cl_head` 2.59%); +235FE's calls 142 → 145, the draw a call 0.087% → 0.090%. The clipped rows' spans are mostly clipped out or skipped (`cl_next`'s loop branch 0.32%, the colour and pop exits hot), so the loop's per-span head, at some 50 instructions, costs what the generated loop did, and that loop seldom called the walk | | |
| 31 | FLIGHT's scaled sprite row's clipped loop native (owner, 2026-12-10; `annotations/hle.csv` `sprite_row` to +2386A, `src/runtime/compute_sprite_row.s` `cl_loop`): unlike step 30, the loop head reads only what a span's fate needs (the colour, the clamped start against [4ADCh], the end against 0 and [4ADAh]), so a skipped span costs 3 to 12 instructions; the state skipped spans leave (AX, BX, DX, DI, the stack word) is settled once at the row's end from the last span that set it (`cl_settle`); a drawn span checks its start and end cells, pushes the segment and goes through the walk loop's direct-path checks (`sr_direct`, shared) to the cells' bytes (`cl_cells`) or the RET plant. Controls: `make t-sprite-row` (new synthetic clipped rows at up to 63 packets: both bounds, starts below 0, a bound below 0, the low bound above the high, cells at negative indices, end cells past the cells, cell 5's store under a low DS) and its 75 plants, all caught; the row's exit +237CF a run-through exit (`annotations/hle.csv` `0x237cf+`): the clipped loop is in the row's body, its head no poll point, and the references' interrupts there are posted at the row's endpoints (`row_deferrals`); host lockstep at m12 and m17 resumed on a host image of this change, and `--row-defer` at m17 with its control (the interrupts replayed at the dropped points) failing; the Sound Blaster build, its nebulae window the same 8.36 fields as the measured arm's. Arms: `bbe1945` and this, `tools/perf_film.py --scene nebulae --keep-capture` (the owner's nebula film, three nebulae in view; 68030 model), one run each | the generated clipped loop 8.90% of the 100-field capture → 0.00%, the cell walk +24A4F 2.56% → 0.14%; the draw (+235FE, the native and the walk) 25.70% → 19.52%, +235FE's calls 172 → 181, 0.149% → 0.108% of the capture a call; the frame interval 9.10 → 8.36 fields, 182 → 167 ms (11 and 12 frames in the window). `--scene explosion` (no clipped rows to speak of): the draw 7.33% → 7.46%, 198 → 202 ms, its mark 58 fields later in this arm's run | |
| 32 | The scaled sprite row's packet decode by tables (owner, 2026-12-12: the sprite decode first; `src/runtime/compute_sprite_row.s` `sr_packet`): per packet byte the two values that depend on it alone, the span's colour bytes ([SI+1] = (b >> 3) & 1Eh, [SI] that >> 1) and BP's form of the width index (((b & 0Fh) * 2) xor 7FFFh), from 256-word tables (`sr_colours`, `sr_widths`), the colour word stored at once; the width fraction added from memory. 12 instructions a packet, 19 before. Controls: `make t-sprite-row` (its resume and walk expectations brought to step 31's run-through exit, which had left them stale) and its 75 plants, all caught (`store` on the table's store; `pop` on the pop's SP, as the loop no longer touches BX's register and its reload is a no-op); host lockstep at m12 and m17 resumed on a host image of this change. Arms: `c4ef877` and this, `tools/perf_film.py --scene nebulae --keep-capture` (68030 model), one run each, cycles per instruction of the native | `sr_packet` 3.39% → 2.81% of the 100-field capture (48,139 and 48,859 packets: 71 → 58 cycle units a packet, -18%); the native in all 16.45% → 16.10%; the frame interval 169.1 → 170.0 ms mean (11 and 10 intervals, within a field's step). The colour store costs what the three instructions did (0.56% of the capture); the gain is the width index | |
| 33 | The scaled sprite row's direct-path window once per row segment (`src/runtime/compute_sprite_row.s` `sr_segment`): a span compares the row segment (the stack word POP DS takes) with the last one found in 32D4h..9000h, kept in a frame word (24(sp), the frame 28 bytes), and checks the window only when it differs, so a segment switched by a skipped span (+2379E) or pushed by a clipped span is checked again; the walk loop's span goes to its whole-cells check and `sr_cells` without the loop selector (the clipped loop to `cl_whole`, `cl_cells`), the window check one copy for both loops. Layout: the walk loop's span path from `sr_head` through the whole-cells check, `sr_cells` and the loop's end is one 234-byte block, `sr_back` and the plant path outside it: first placed as before, the block's start and `sr_cells`' loop fell on the same lines of the 68030's 256-byte instruction cache and the gain was lost (MEASURED: the native 16.09% → 16.12%, `sr_restored` 0.137% → 0.577% at the same 26,006 and 27,123 runs). Controls: `make t-sprite-row` (new clipped rows with a span into a later cell's operand, for `cl_whole`) and its 78 plants, all caught (the window's low and high checks, each loop's compare, both whole-cells checks, the clipped loop's selector); a plant keeping the segment before its check escaped every case (no row draws a span by the direct path after a plant-path span whose segment lies outside the window) and is not kept; host lockstep at m12 and m17 resumed on a host image of this change. Arms: step 32 and this, `tools/perf_film.py --scene nebulae --keep-capture` (68030 model), one run each, cycles per instruction of the native | the native 16.09% → 15.10% of the 100-field capture (26,783 and 27,858 walk-loop spans); `sr_direct`, `sr_cellsel` and `sr_head` 4.08% → 2.15% with `sr_whole` and `sr_segment` 0.70%; the frame interval 170.0 → 165.5 ms mean (10 and 11 intervals, within a field's step) | |
| 34 | The scaled sprite row's clipped loop's left bound in a register and its span path in one place (owner, 2026-12-12: the clipped loop's decode and layout; `src/runtime/compute_sprite_row.s` `cl_reload`): [4ADA] is read into a0 at `cl_reload` (after every drawn span's stores, which may write it), and the loop's test and `cl_draw`'s start clamp compare and take a0 instead of the memory word; the direct path (`sr_direct`, `cl_whole`) moves from before the plant path to the end of `cl_draw` and falls into `cl_cells`, `cl_drawn` falls into the settle, so the span path runs `cl_reload` through `cl_drawn` without a jump back over cold code. The path is 362 bytes, more than the 68030's 256-byte instruction cache, so the draw's lines still evict the loop's: the misses moved from `cl_loop` and `cl_draw` into `cl_cells` and its cell run (MEASURED: `cl_cells`' `bra.s` into its cells 0.012% → 0.149%, its `suba.l` and `move.w #32767` 0.017% → 0.075% and 0.034% → 0.091% at 8,182 and 8,297 drawn spans). Controls: `make t-sprite-row` and its 79 plants, all caught (a new plant reads the bound from [4ADC]); host lockstep at m12 and m17 resumed on a host image of this change. Arms: step 33 and this, `tools/perf_film.py --scene nebulae --keep-capture` (68030 model), one run each, cycles per label of the native (the scene times no frames) | the clipped section (`sr_clipped4` through `sr_tail4`) 4,364,777 → 4,315,133 cycle units over 22,279 and 22,564 span tests: 195.9 → 191.2 a test (−2.4%); `cl_loop` 47.1 → 39.7 a test, `cl_draw` 181.7 → 154.9 a drawn span, `cl_cells` with its cells 57.7 → 91.4 a drawn span; the native 16.08% → 15.77% of the capture, mostly from 3% fewer walk-loop spans (28,599 and 27,686) | |
| 35 | The scanline walk's VRAM marks once a line (owner decision 2026-12-14, the hyperspace streaks, `docs/design.md` "The scanline walk's native"; `src/runtime/compute_walk.s` `sw_flush`): a fill's or background copy's bytes, which called `rt_vram_mark` each (`sw_mark`), widen the line's hull [`sw_vlo`, `sw_vhi`) in `sw_fill` and `sw_copy` where they already hold DI and its end; `sw_flush` marks the hull at the line's end (+22DCB) and at a walk's exit. A line's stores are one row's ([2F32h] + DX), so the hull is the bytes written between; a run past FFFFh is marked at once. In the worst streak frames 1,565 marks a frame became 130 (MEASURED). Controls: `make t-span-walk` (426 runs) with a new check that the marks stay within each frame row's hull of the native's writes, and its 47 plants, all caught (six new: the line's flush, the exit's flush, the hull's ends by a fill and by a copy, the flush's mark); host lockstep at m12 and m17 on a host image of this change. Arms: `tools/perf_film.py --scene hyperspace --keep-capture` (68030 model), the image of `b9d27c6` and this, one run each, `tools/perf_frames.py --min-spans 2800` (the frames with 2,800 spans or more; the runs' frames differ, as the sequence starts 23 to 25 fields apart between runs) | runtime only | 6 frames of 3,062 spans → 10 of 3,270: per span the VRAM tracking (`vram_span`, `rt_vram_mark`, `vram_seg`, `sw_mark`) 178 → 12 cycle units and `sw_fill` 62 → 77 (the hull's compares), the walk with the tracking 1,351 → 1,231, the frame 3,357 → 3,121 (the frame's share of the tracking about 4.5%). A first form that widened the hull in a called routine (`sw_acc`, a push, a mask and absolute loads) cost 74 a fill: 1,255 a span |
| 36 | The span sort's insertion by record size (the hyperspace streaks, as step 35; `src/runtime/compute_spans.s`): a loop per record size moving a key and a record a pass, the word before KEYS (0) as the stop, in place of the record size and KEYS's start tested on every move. MEASURED, the worst streak frames (2,800+ spans, `perf_film --scene hyperspace --keep-capture`, one run per arm, step 35's and this): 39.7 → 14.2 cycle units a move (34,452 moves; insertions 38.0 → 36.0, records 20.0 → 20.5); on this run's frames (5,742 moves a frame) the sort 24% less, about 147,000 units a frame, 1.6% of a frame (2.2% at step 35's 8,555 moves a frame). DERIVED: the per-instruction cycles of both arms over their frames, each arm's code costed per call, record, insertion and move and the old costs applied to this run's counts. |
| 37 | The scanline walk's short fills (the hyperspace streaks, as step 35; `src/runtime/compute_walk.s` `sw_fill`): one to three bytes written in place, DI + CX by a word add whose carry takes the end at or past 10000h aside, without the saved registers, the 32-bit end and the call to `hfill` (which longer fills keep). MEASURED, the worst streak frames (2,800+ spans, `perf_film --scene hyperspace --keep-capture`, one run per arm, step 36's and this): 175.4 → 112.2 cycle units a fill (`sw_fill` and `hfill`; 1,670 fills a frame, 1,512 of one to three bytes), about 105,000 units a frame, 1.1% of a frame; the walk 1,205 → 1,157 a span. |
| 38 | The scanline walk's resolver checkpoint (the hyperspace streaks; `src/runtime/compute_walk.s` `CKPT`, `sw_back`): its fields through one base register, SP saved with the registers, the stack top [2F36h] only at exit 4 and the count [2F3Dh] not at all (0 at +22C95). MEASURED, the worst streak frames (as step 37, one run per arm, step 37's and this): the checkpoint and call at +22BDB 155.2 → 97.9 cycle units (1,431 and 1,519 a frame), about 1,900 checkpoints a frame, about 108,000 units a frame, 1.1% of a frame; the walk 1,157 → 1,109 a span. |
| 39 | The scanline walk's edge merge and span emitter (the hyperspace streaks; `src/runtime/compute_walk.s` +2280D, +22E1B..+22EA3): X as AX >> 7 in one shift, the long-span test one compare, the span list's colour compared in place (its byte of the word just read) and the record's index kept across the merge instead of formed again. MEASURED, the hyperspace scene, one run per arm (step 38's and this), captures 1 and 3 kept (`tools/perf_frames.py`): the runs drew different frames (no frame matched by its counts), so per span over the walk-heavy frames: 2000+ spans (9 frames an arm) the walk 1,142.7 → 1,122.4 cycle units a span (-1.8%), 1500+ -1.3%, 1000+ -0.5%, 500+ -1.2%; the frame per span not comparable (other content differs). Per block the costs moved both ways with the code's layout (+2280D 73.3 → 77.7 units an entry with two instructions fewer, +22E3E 39.1 → 49.3; +22E4D 36.0 → 25.1, +22E95 33.3 → 21.2): the 68030's instruction fetch, not the instruction count, sets them. |

Measured and not taken: the ES guard's cache hit on the main path (the hit inline after
the D001h compare, a miss and the video check out of line, the CCR saved on the main
path where a flag is still read or X carries the guest CF in), priced at −2.4% of m17,
measured m17 423,219,363 → 436,826,064 (+3.22%; generated only: the old out-of-line
labels −22.0M, code bytes outside loops +15.6M against −12.8M inside them, as the
inlined hits grew the hot loops, and taken branches +485K at ES values below D001h;
`tools/cost_meter.py m17-combat-film`, `--compare` against step 12's meter, in lockstep).

Measured and not taken (owner decision 2026-12-03 to try it): a native of the object scan loop of FLIGHT's per-frame update, FLIGHT.OVL+06B54..+06B7F to its endpoints +06B39, +06B81 and +06B9D, the index and its product in registers across the passes, each type byte read after the frame's writes, against the original x86 under `tools/compute_oracle.py` on the recorded m17 entries and synthetic tables (132 runs, 25 plants caught); host lockstep at m12, 0 problems. m17 360,615,623 → 360,786,596 (+0.05%; the loop 1,820,399 → 252,868 generated and the native 2,075,564: 6,435 entries of about 2.5 passes each, its cost per pass 54 model cycles against 111 and about 180 per entry; 16,326,954 and 16,129,809 guest instructions, the difference the loop's own). The fire scene, three runs per arm against the proximity native's tree: medians 100 ms each; means 96.9, 96.9, 95.6 → 97.6, 99.7, 99.3 ms (window 286, 286, 282 → 288, 294, 293 fields), the ranges apart, slower; in the profiles FLIGHT.OVL+06344 5.79–5.82% → 4.23–4.41% and the native about 1.3%.
