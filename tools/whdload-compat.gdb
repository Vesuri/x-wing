# Drive real Amiga input devices on the WHDLoad game.
define raw_key
  eval "monitor key %x 1", $arg0
  monitor fields 5
  eval "monitor key %x 0", $arg0
  monitor fields 15
end
define mouse_click
  monitor input JOY1_FIRE_BUTTON 1
  monitor fields 5
  monitor input JOY1_FIRE_BUTTON 0
  monitor fields 15
end
define memory_floor
  set $chip = *(unsigned *)0x100
  set $fast = *(unsigned *)0x104
  if !$chip || !$fast || $chip == 0xffffffff || $fast == 0xffffffff
    echo The kickemu counters are unavailable\n
    quit 1
  end
  printf "MEMFREE fields=%u cache=%u speech=%u/%u chip=%u fast=%u\n", amiga_frames, amiga_audio_effect_cached, sb_started, sb_ended, $chip, $fast
end
