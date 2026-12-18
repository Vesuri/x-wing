# Open work

## Compatibility checks (P9)

- **P9.5** Verify both digital and proportional joystick input on a real A1200.
  [Hardware check](whdload.md#a1200-joystick-check)

## Shared translator and replay

- Isolate poll visits and interrupt deliveries by caller for shared callees.
  The FLIGHT edge emitter and the parked music track lookup need this support
  and fresh DOS poll references. [Shared poll points](perf-method.md#shared-poll-points)

## Optional audio

- Use `rt_irq0_owed()` for Paula key-on timestamps so a held IRQ0 tick keeps
  its owed time. Port the helper from AmigaXDev `24e7d5e` and compare the
  `po_stats` late, timed and `lines_max` counters over a matched music scene.
  Keep the change if late key-ons do not increase.
