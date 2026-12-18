# Open work

## Performance (P8)

[Gate 7](port-plan.md#p8-speed-gate-7) and the
[performance methods](perf-method.md#instruments) define the checks and fixtures.

### Flight performance

1. Price retaining the selected scanline edge index in a register over the
   merge using the profiled hyperspace scenario. Keep the original-game
   oracle and sabotage checks and run the relevant lockstep fixtures,
   including the full set if guest walk state moves across a line or exit.
   [Hyperspace profile](perf-method.md#hyperspace-arrival)
2. Shorten the cockpit redraw hitch when returning from the outside view.
   The VRAM marking trial saved work inside the blit but the redraw still
   crossed 23 fields. [Hyperspace profile](perf-method.md#hyperspace-arrival)
3. Finish the Gate 7 fidelity and performance checklist and record the
   final m17 frame timing as a regression benchmark.
   [Gate 7](port-plan.md#p8-speed-gate-7)

The edge emitter depends on isolating shared callees so a native can skip
their poll points without affecting other callers. The music driver's track
lookup is parked and has the same dependency. Both need fresh DOS poll
references after a fix. [Shared poll points](perf-method.md#shared-poll-points)

### Intro performance (1.5)

- **7.1. Price a shared C2P change on the PAL `a1200-040` preset.** Count the
  32-pixel groups changed by screen compare and converted at each back bitmap
  age. Pin and compare Kalms' `c2p1x1_8_c5_040` with reversed input against
  the current kernel on TIE attack and late Turkana. Include tracking overhead
  when pricing tighter dirty bounds and include the narrow launch and Ackbar
  rectangles. Keep an improvement only if ready-to-ready time falls and the
  output matches in `t-c2p-vga`, its plants and matched captures of both
  bitmaps. Recheck the launch burst, the rest of launch and the hangar-prep
  control. If launch still trails DOS, price inlining four- to eight-byte
  packets in the clipped decoder and verify scratch writes and EMS boundaries
  with `t-sprite-decode` and `t-sab-sprite-decode`.
  [PAL comparison](perf-method.md#full-intro-comparison-on-both-pal-presets) ·
  [Launch profile](perf-method.md#launch-burst-and-hangar-prep-control)

## Compatibility checks (P9)

1. Measure Fast and Chip RAM low-water marks in flight and on a start with
   an existing `sfx.cache`. [WHDLoad memory](whdload.md#memory)
2. Fix the debugger attachment on the bare A1200 setup and measure the
   minimum Fast RAM for a direct start, testing below the documented 8 MiB.
   [Workbench test](release.md#pipeline)
3. Verify live playback on an Amiga of a flight speech block from the EMS
   page frame. [Speech playback](translator-design.md#sound-d10)
4. Verify that a pilot saved under WHDLoad persists after quitting to
   Workbench. [WHDLoad tests](whdload.md#tests)
5. Verify both digital and proportional joystick input on a real A1200.
   [Gate 8](port-plan.md#p9-release-gate-8)

## Optional audio

- Use `rt_irq0_owed()` for Paula key-on timestamps so a held IRQ0 tick keeps
  its owed time. Port the helper from AmigaXDev `24e7d5e` and compare the
  `po_stats` late, timed and `lines_max` counters over a matched music scene.
  Keep the change if late key-ons do not increase.
