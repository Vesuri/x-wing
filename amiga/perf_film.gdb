# P8 frames fixture (docs/perf-method.md): the combat film (m17) or the intro's Star
# Destroyer scene on the image that runs, driven by a KEYS script (tools/perf_film.py)
# that marks the window start with `shot`. From the mark: the PAL field at each of the next FRAMES visits to the
# scene's frame label @LABEL@ (the film: reference/milestones.csv `frame`), one gdb
# stop per frame outside any capture, then a @FIELDS@-field instruction profile (100 but
# for --scene speech). SB_COUNT: the Sound Blaster blocks started and ended, the Chip
# cache's hits and misses and the fields inside I/O windows, at the mark and the window's
# end. PO_STATS: paula_out's counters at the profile's start and end. @FRAMES@, @LABEL@, @FIELDS@ and @OUT@ are filled by tools/perf_film.py.
set pagination off
set confirm off
break plat_exit
commands
  silent
  printf "XWING_PERF_EXIT\n"
  quit 1
end
break *rt_stop
commands
  silent
  x/s *(char **)($sp+4)
  quit 1
end
break amiga_start_return
commands
  silent
  printf "XWING_PROGRAM_RETURNED %d\n", *(int *)($sp+4)
  quit 1
end
break amiga_script_mark
continue
delete $bpnum
printf "WINDOW_MARK field %u presents %u\n", amiga_frames, amiga_presents
printf "SB_COUNT mark started %u ended %u hits %u misses %u io_fields %u\n", sb_started, sb_ended, sb_cache_hits, sb_cache_misses, amiga_io_frames
break @LABEL@
set $n = 0
while $n < @FRAMES@
  continue
  printf "FRAME %d field %u\n", $n, amiga_frames
  set $n = $n + 1
end
delete $bpnum
printf "SB_COUNT end started %u ended %u hits %u misses %u io_fields %u\n", sb_started, sb_ended, sb_cache_hits, sb_cache_misses, amiga_io_frames
printf "PROFILE_START field %u\n", amiga_frames
printf "IRQ0 start runs %u bios %u\n", rt_irq0_runs, rt_irq0_bios
printf "PO_STATS start fields %u restarts %u timed %u late %u untimed %u scans %u lines_max %u stale %u max_field %u max_line %u max_gap %u\n", po_stats.fields, po_stats.restarts, po_stats.timed, po_stats.late, po_stats.untimed, po_stats.scans, po_stats.lines_max, po_stats.stale, po_stats.max_field, po_stats.max_line, po_stats.max_gap
monitor profile @FIELDS@ "" "@OUT@"
printf "PROFILE_END field %u\n", amiga_frames
printf "IRQ0 end runs %u bios %u\n", rt_irq0_runs, rt_irq0_bios
printf "PO_STATS end fields %u restarts %u timed %u late %u untimed %u scans %u lines_max %u stale %u max_field %u max_line %u max_gap %u\n", po_stats.fields, po_stats.restarts, po_stats.timed, po_stats.late, po_stats.untimed, po_stats.scans, po_stats.lines_max, po_stats.stale, po_stats.max_field, po_stats.max_line, po_stats.max_gap
printf "XWING_PERF_OK\n"
quit 0
