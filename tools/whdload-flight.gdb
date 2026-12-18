# Follow the live m14 route to Destroy Imperial Convoy. Keep the windows in
# emulated fields and leave the controls alone during the battle.
source tools/whdload-pilot.gdb
raw_key 0x4e
raw_key 0x44
monitor fields 450
raw_key 0x4e
raw_key 0x44
monitor fields 550
raw_key 0x44
monitor fields 550
raw_key 0x4f
raw_key 0x4e
raw_key 0x44
monitor fields 450
raw_key 0x4f
raw_key 0x4e
raw_key 0x44
monitor fields 850
monitor fields 6000

# The flight poll proves the game reached the cockpit. Bound the search so
# staying in a menu or exiting the game cannot pass.
break *rt_stop
break amiga_start_return
break Audio::verticalBlank()
ignore $bpnum 60
tbreak FLT_1B7D2
continue
if $pc != (unsigned int)&FLT_1B7D2
  echo Did not reach the generated flight poll\n
  quit 1
end
memory_floor

# Track the completed block back to its EMS frame address via the cache.
# The host verifies the actual converted PCM bytes against the DOS asset.
set $i = 0
set $pcm = (int8_t *)0
set $bytes = 7177
while $i < sizeof('sb_cache.c'::e) / sizeof('sb_cache.c'::e[0])
  if 'sb_cache.c'::e[$i].linear == 0xe9741 && 'sb_cache.c'::e[$i].length == $bytes
    set $pcm = 'sb_cache.c'::arena + 4096 * 'sb_cache.c'::e[$i].first
    loop_break
  end
  set $i = $i + 1
end
if !$pcm || 'sb_play.c'::b.pcm != $pcm || 'sb_play.c'::b.phase != 0 || sb_started != sb_ended || rt_sb_playing
  echo The EMS block did not complete playback\n
  quit 1
end
printf "EMS_SPEECH bytes=%u rate=%u started=%u ended=%u\n", $bytes, 'sb_play.c'::b.rate, sb_started, sb_ended
