#!/usr/bin/env python3
"""Scout a KEYS route on the Amiga image: the screen every N fields as PNGs.

  . amiga/env.sh; python3 tools/route_shots.py OUT --keys KEYS [--every 250] [--from 0] [--until 8000]

Runs the image under GDB in perf_film.py's machine (the 68030 cycle-exact preset, the
same seeds), so the fields match a fixture's KEYS timings. At the first plat_present at
or after each multiple of --every fields it dumps the guest's mode 13h window and DAC
(the window byte-reversed below rt_guest - A0000h, as tools/c2p_bench.py reads it), and
a converter writes OUT/shot-FIELD.png while the run goes, so a route that goes wrong is
seen within a minute. The keys go in a file on the game's drive (KEYS=@KEYS.TXT), since
the Shell refuses a long line. The run ends at --until fields, or at a stop, an exit or the
program's return. At the first plat_present after each step of the key script it logs
STEP (the field, the presents, the guest's mouse reads and keyboard polls, the steps
left) and dumps that screen too, so a route shows which screen took each key. Images
are of the original's screens: they stay in ignored tmp/.
"""
import argparse
import os
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import seeds  # noqa: E402
from perf_film import check_emulator, share  # noqa: E402
from snap_png import write_png  # noqa: E402

GDB = """set pagination off
set confirm off
break plat_exit
commands
  silent
  printf "XWING_SHOTS_EXIT\\n"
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
  printf "XWING_PROGRAM_RETURNED %d\\n", *(int *)($sp+4)
  quit 1
end
break plat_present
set $next = @FROM@
set $ks = key_script
while $next <= @UNTIL@
  continue
  if key_script != $ks
    set $ks = key_script
    printf "STEP %u presents %u mouse %u keyboard %u next %s\\n", amiga_frames, amiga_presents, amiga_mouse_reads, rt_key_polls, key_script
    set $win = *(unsigned *)&rt_guest - 0xa0000
    eval "dump binary memory @OUT@/w%u.bin %u %u", amiga_frames, $win - 63999, $win + 1
    eval "dump binary memory @OUT@/d%u.bin %u %u", amiga_frames, (unsigned)rt_dac, (unsigned)rt_dac + 768
  end
  if amiga_frames >= $next
    set $win = *(unsigned *)&rt_guest - 0xa0000
    eval "dump binary memory @OUT@/w%u.bin %u %u", amiga_frames, $win - 63999, $win + 1
    eval "dump binary memory @OUT@/d%u.bin %u %u", amiga_frames, (unsigned)rt_dac, (unsigned)rt_dac + 768
    printf "SHOT %u presents %u mouse %u keyboard %u\\n", amiga_frames, amiga_presents, amiga_mouse_reads, rt_key_polls
    set $next = amiga_frames - amiga_frames % @EVERY@ + @EVERY@
  end
end
printf "XWING_SHOTS_OK\\n"
quit 0
"""


def convert(out: Path) -> None:
    for w in sorted(out.glob("w*.bin")):
        field = w.stem[1:]
        d = out / f"d{field}.bin"
        if not d.exists() or w.stat().st_size != 64000 or d.stat().st_size != 768:
            continue
        window, dac = w.read_bytes(), d.read_bytes()
        palette = [bytes(min(255, c * 255 // 63) for c in dac[i * 3:i * 3 + 3]) for i in range(256)]
        # pixel a at the window's top address minus a
        write_png(out / f"shot-{int(field):05d}.png", 320, 200,
                  b"".join(palette[window[63999 - a]] for a in range(64000)))
        w.unlink()
        d.unlink()


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("out", type=Path)
    ap.add_argument("--keys", default="")
    ap.add_argument("--every", type=int, default=250)
    ap.add_argument("--until", type=int, default=8000)
    ap.add_argument("--from", dest="start", type=int, default=0, help="the first shot's field")
    ap.add_argument("--seeds", default="m17-combat-film")
    ap.add_argument("--film", action="append", default=[],
                    help="also place this pinned file of ref/films/ (e.g. NEBULAE.CLP)")
    ap.add_argument("--exe", type=Path, default=ROOT / "amiga/out/XWing.exe")
    ap.add_argument("--elf", type=Path, default=ROOT / "amiga/out/XWing.elf")
    ap.add_argument("--timeout", type=int, default=1800)
    args = ap.parse_args()
    check_emulator()
    out = args.out.resolve()
    if (out / "gdb.log").exists():
        sys.exit(f"{out} already used")
    seed, run = out / "seed", out / "run"
    for d in (seed, run):
        d.mkdir(parents=True, exist_ok=True)
    if args.seeds:
        seeds.place(seeds.files(args.seeds), seed)
    seeds.place([seeds.pinned(name) for name in args.film], seed)
    if args.keys:
        (seed / "KEYS.TXT").write_text(args.keys + "\n")    # KEYS=@file: no Shell line limit
    (out / "shots.gdb").write_text(GDB.replace("@UNTIL@", str(args.until)).replace("@FROM@", str(args.start)).replace(
        "@EVERY@", str(args.every)).replace("@OUT@", os.path.relpath(out, ROOT / "amiga")))
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    env = dict(os.environ, DEBUG_PORT=str(port), FSUAE_PORT_PINNED="1", FSUAE_CLAIM_STRICT="1",
               AMIGA_CPU="68030", AMIGA_SETUP="a1200-030", XWING_ELF=str(args.elf.resolve()),
               XWING_ARGS="KEYS=@KEYS.TXT" if args.keys else "", XWING_SEED_DIR=str(seed),
               FSUAE_RUN=os.path.relpath(run, ROOT / "amiga"), EXTRA_ARGS="--uae_mmu_model=0")
    for k in ("CPU", "FAST_KB", "FAST_MEMORY"):
        env.pop(k, None)
    done = threading.Event()

    def converter():
        while not done.wait(2):
            convert(out)
    t = threading.Thread(target=converter, daemon=True)
    t.start()
    with (out / "gdb.log").open("w") as log:
        try:
            r = subprocess.run([str(ROOT / "amiga/debug.sh"), "", str(out / "shots.gdb"), str(args.exe.resolve())],
                               env=env, stdout=log, stderr=subprocess.STDOUT, timeout=args.timeout, cwd=ROOT / "amiga")
            code = r.returncode
        except subprocess.TimeoutExpired:
            subprocess.run(["bash", "-c", 'source "$1"; fsuae_kill_recorded "$2" fs-uae', "-",
                            str(share() / "fsuae_common.sh"), str(run.resolve() / "fsuae.pid")])
            code = -1
    done.set()
    t.join()
    convert(out)
    lines = (out / "gdb.log").read_text().splitlines()
    print("\n".join(x for x in lines if x.startswith(("SHOT", "STEP", "XWING_"))))
    return 0 if code == 0 and "XWING_SHOTS_OK" in lines else 1


if __name__ == "__main__":
    sys.exit(main())
