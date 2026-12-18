# Open work

## Performance (P8)

[Gate 7](port-plan.md#p8-speed-gate-7) and the
[performance methods](perf-method.md#instruments) define the checks and fixtures.

### Flight performance

- Finish the Gate 7 fidelity checks for row marking and VRAM tracking.
  [Gate 7](port-plan.md#p8-speed-gate-7)

The edge emitter depends on isolating shared callees so a native can skip
their poll points without affecting other callers. The music driver's track
lookup is parked and has the same dependency. Both need fresh DOS poll
references after a fix. [Shared poll points](perf-method.md#shared-poll-points)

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
