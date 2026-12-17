# Full intro timing. Optional profiles and credits checks stop at their anchors.
# The timing stamps are taken by the Amiga observer.
set pagination off
set confirm off
set $intro_at_1c82 = 0
break plat_exit
commands
  silent
  printf "INTRO premature exit\n"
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
  printf "INTRO premature return\n"
  quit 1
end
@PROFILE@
break *FE_01C82
commands
  silent
  if intro_observer_error || amiga_ntsc || @SHOT_CHECK@ || intro_copy_count == 0 || intro_sample_count == 0 || intro_show_count == 0
    printf "INTRO invalid observer data: error=%u ntsc=%u copies=%u shows=%u samples=%u shots=%u\n", intro_observer_error, amiga_ntsc, intro_copy_count, intro_show_count, intro_sample_count, intro_shot_count
    quit 1
  end
  dump binary memory @OUT@/copies.bin &intro_copies &intro_copies[intro_copy_count]
  dump binary memory @OUT@/shows.bin &intro_shows &intro_shows[intro_show_count]
  dump binary memory @OUT@/samples.bin &intro_samples &intro_samples[intro_sample_count]
  dump binary memory @OUT@/screens.bin &intro_screens (&intro_screens[intro_shot_count])
@PHASES@
  printf "INTRO_OK %u %u %u %u %u\n", amiga_frames, intro_copy_count, intro_show_count, intro_sample_count, intro_shot_count
  set $intro_at_1c82 = intro_copy_count
  @FINISH@
end
continue
quit 1
