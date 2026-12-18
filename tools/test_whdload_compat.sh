#!/bin/bash
# From the repository root:
#   nice -n 10 bash tools/test_whdload_compat.sh save tmp/RUN INSTALLED
#   nice -n 10 bash tools/test_whdload_compat.sh warm tmp/RUN INSTALLED CACHE
#   nice -n 10 bash tools/test_whdload_compat.sh flight tmp/RUN INSTALLED
# INSTALLED is the fresh X-Wing drawer from test_release_installer.py.
# XWING_ELF defaults to the matching unstripped release build's symbol file.
set -euo pipefail
mode=$1
FSUAE_RUN=$2
installed=$3
elf=${XWING_ELF:-build/amiga-release/out/XWing.elf}
case "$FSUAE_RUN" in tmp/*) ;; *) echo "Use a fresh directory under tmp/" >&2; exit 1 ;; esac
[ ! -e "$FSUAE_RUN" ] || { echo "$FSUAE_RUN already exists" >&2; exit 1; }
[ ! -e "$installed/data/LUKE.PLT" ] || { echo "Use a fresh install without LUKE.PLT" >&2; exit 1; }
case "$mode" in
  save) slave="$installed/X-Wing.slave"; batch=(-batch) ;;
  warm) slave=build/whdload/MemFree.slave; batch=(-batch); cache=$4 ;;
  flight) slave=build/whdload/MemFree.slave; batch=(-batch) ;;
  *) echo "Expected save, warm or flight" >&2; exit 1 ;;
esac
. amiga/env.sh
. "$FSUAE_COMMON"

for input in "$KICKSTART_A1200" "$KICKSTART_A1200.RTB" "$WORKBENCH_ADF" "$SETPATCH" "$WHDLOAD_BINARY"; do
  want=$(awk -v name="$(basename "$input")" '$2 == name { print $1 }' manifest/whdload-test.sha256)
  got=$(shasum -a 256 "$input" | cut -d' ' -f1)
  [ "$got" = "$want" ] || { echo "Unexpected input $input" >&2; exit 1; }
done
root=$PWD
(cd "$installed/data"; shasum -a 256 -c "$root/manifest/dos-installed.sha256" --quiet)
landru=$(awk '$2 == "LANDRU.CFG" { print $1 }' manifest/dos-configured-sb.sha256)
[ "$(shasum -a 256 "$installed/data/LANDRU.CFG" | cut -d' ' -f1)" = "$landru" ]
cmp -s "$installed/data/OPTIONS.CFG" "$installed/data/FASTYES.CFG"

# Find the loaded code from the executable's relocation-free entry prefix.
# Kickemu has no FS-UAE process trigger for this RunCommand invocation.
mkdir "$FSUAE_RUN"
if [ "$mode" != save ]; then
  python3 tools/hunk_relocs.py --release-of "${elf%.elf}.exe" "$installed/data/X-Wing"
  python3 - "$installed/data/X-Wing" "$elf" > "$FSUAE_RUN/symbols.gdb" <<'PY'
from pathlib import Path
import struct
import sys

sys.path.insert(0, "tools")
from hunk_relocs import HUNK_CODE, records

_, hunks, _ = records(Path(sys.argv[1]).read_bytes())
kind, _, *signature = struct.unpack(">6I", hunks[0][:24])
if kind != HUNK_CODE:
    sys.exit("Expected X-Wing's entry in the first hunk")
print("set $exec = *(unsigned *)4")
print("set remote search-memory-packet off")
print("find /w1 $exec, $exec + 0x40000,", ", ".join(hex(w) for w in signature))
print("if $numfound != 1\n  quit 1\nend")
print("set $text = $_")
prev = "text"
for section in ("rodata", "init_array", "data", "bss"):
    print(f"set ${section} = (*(unsigned *)(${prev} - 4) << 2) + 4")
    prev = section
print(f'add-symbol-file "{sys.argv[2]}" $text -s .rodata $rodata '
      '-s .init_array $init_array -s .data $data -s .bss $bss')
print('if !rt_guest || !amiga_frames\n  quit 1\nend')
PY
fi

boot="$FSUAE_RUN/boot"
game="$FSUAE_RUN/game"
mkdir -p "$boot/s" "$boot/c" "$boot/devs/Kickstarts" "$game/data"
cp "$SETPATCH" "$boot/c/SetPatch"
cp "$KICKSTART_A1200" "$KICKSTART_A1200.RTB" "$boot/devs/Kickstarts/"
cp "$WHDLOAD_BINARY" "$game/WHDLoad"
cp "$slave" "$game/X-Wing.slave"
cp -Rp "$installed/data/." "$game/data/"
if [ "$mode" = warm ]; then
  cp "$game/data/FASTNO.CFG" "$game/data/OPTIONS.CFG"
  cp "$cache" "$game/data/sfx.cache"
fi
printf 'Expert\nReadDelay=0\n' > "$boot/s/WHDLoad.prefs"
cat > "$boot/s/startup-sequence" <<'WB'
DH0:c/SetPatch QUIET
DF0:C/Assign C: DF0:C
Assign LIBS: DF0:Libs
Assign DEVS: DH0:devs
MakeDir RAM:ENV
Assign ENV: RAM:ENV
LoadWB
Stack 16384
FailAt 999
CD DH1:
Echo started >DH0:started
WHDLoad X-Wing.slave PRELOAD SPLASHDELAY=0 NOREQ >DH0:whd-result
If WARN
Echo failed >DH0:failed
Else
Echo returned >DH0:returned
EndIf
EndCLI >NIL:
WB

AMIGA_SETUP=a1200-030 EXTRA_ARGS=--zorro_iii_memory=16384
WINDOW=none WARP=1 DEBUG=1 DETERMINISTIC=1 JOY0=none JOY1=none
fsuae_claim_port
fsuae_options
trap fsuae_stop EXIT
FSUAE_LOG="$FSUAE_RUN/emulator.log" fsuae_launch --hard_drive_0="$boot" --hard_drive_0_priority=10 \
  --hard_drive_1="$game" --floppy_drive_0="$WORKBENCH_ADF"
for _ in $(seq 1 30); do
  lsof -nP -iTCP:"$DEBUG_PORT" -sTCP:LISTEN >/dev/null 2>&1 && break
  kill -0 "$FSUAE_PID" 2>/dev/null || exit 1
  sleep 1
done

if [ "$mode" = save ]; then
  gdb_end=(-x tools/whdload-save.gdb)
else
  gdb_end=(-x "$FSUAE_RUN/symbols.gdb")
  if [ "$mode" = warm ]; then
    cat >> "$FSUAE_RUN/symbols.gdb" <<'GDB'
monitor fields 650
raw_key 0x44
monitor fields 450
memory_floor
if amiga_audio_effect_cached != 1 || sb_started < 2
  quit 1
end
GDB
  else
    gdb_end+=(-x tools/whdload-flight.gdb
      -ex "dump binary memory $FSUAE_RUN/tgtdestr.pcm \$pcm \$pcm + \$bytes")
  fi
fi
m68k-amiga-elf-gdb -nx -q ${batch[@]+"${batch[@]}"} -ex 'set confirm off' -ex 'set pagination off' \
  -ex 'set remotetimeout 360' -ex "target remote 127.0.0.1:$DEBUG_PORT" \
  -x tools/whdload-compat.gdb -ex 'monitor fields 1350' "${gdb_end[@]}"

if [ "$mode" = save ]; then
  [ -s "$boot/returned" ] && [ ! -e "$boot/failed" ] || { echo "WHDLoad did not return" >&2; exit 1; }
  pilot=$(shasum -a 256 "$game/data/LUKE.PLT" | cut -d' ' -f1)
  want=$(awk '$2 == "m06-concourse-pilot-saved/LUKE.PLT" { print $1 }' manifest/milestones-sb.sha256)
  [ "$pilot" = "$want" ] || { echo "Saved pilot differs from DOS" >&2; exit 1; }
  echo "PASS: Help quit returned to Workbench and LUKE.PLT matches DOS m06"
elif [ "$mode" = flight ]; then
  python3 - "$FSUAE_RUN/tgtdestr.pcm" "$installed/data/RESOURCE/BLAST.LFD" <<'PY'
from pathlib import Path
import struct
import sys

pcm = Path(sys.argv[1]).read_bytes()
lfd = Path(sys.argv[2]).read_bytes()
offset = 0
while offset < len(lfd):
    kind, name, size = struct.unpack_from("<4s8sI", lfd, offset)
    offset += 16
    if (kind, name) == (b"BLAS", b"tgtdestr"):
        # The sample starts at byte 33 of the pinned BLAS resource.
        if len(pcm) != 7177 or bytes(byte ^ 0x80 for byte in pcm) != lfd[offset + 33:offset + 33 + len(pcm)]:
            sys.exit("Paula sample differs from tgtdestr")
        print("PASS: EMS speech completed in flight and the Paula sample matches tgtdestr")
        break
    offset += size
else:
    sys.exit("No tgtdestr in BLAST.LFD")
PY
fi
