#!/usr/bin/env python3
"""The C2P bench (docs/perf-method.md): the display's conversion alone, on the shared
a1200-030 preset (cycle-exact 68030, its data cache on through SetPatch), outside the game.

  c2p_bench.py record OUT
  c2p_bench.py run WORKLOAD OUT

record  runs the combat film on the non-release image (amiga/out/XWing.exe, `make amiga`)
        as tools/perf_film.py does, the same KEYS and window: from the window's mark over
        its 60 frames (the film's frame label), every present's rectangles
        (plat_present) and every conversion (c2p_vga_030, its rectangle from the window
        address) in order, into OUT/events.txt and the bench's workload
        OUT/c2p_bench.dat. The workload is the film's geometry, a capture: it stays
        in tmp/. It also checks the conversion on the Amiga: at the first converted
        frame after every EVERY-th, the back bitmap just converted (amiga_display_queued)
        must show every pixel of the window (each bitmap converts every row changed
        since its own last conversion), at least 16 colours in each.
run     boots the bench (amiga/out/c2p_bench.exe, `make -C amiga c2p-bench`;
        tools/c2p-bench/c2p_bench.cpp) with WORKLOAD and reads its results at bench_done:
        per variant the workload's passes and the full screens in timer.device E-clock
        ticks (ReadEClock, its rate reported). Prints ms per film frame (a pass over 60 frames' conversions) and per
        full-screen conversion; OUT/bench.json holds them. Never overwrites a run.
The variants: 0 the copy and c2p1x1_8_c5_bm (before step 14), 1 the copy and Kalms'
c2p1x1_8_c5_030_2 through AmigaXDev's adapter, 2 c2p_vga_030 from the window.
"""
import argparse
import json
import os
import shutil
import socket
import statistics
import struct
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import perf_film  # noqa: E402
import seeds  # noqa: E402

FRAMES = 60
EVERY = 15                 # record's conversion check: the first converted frame after every 15th
PASSES, FULL, VARIANTS = 5, 20, 3
NAMES = ("copy + c2p1x1_8_c5_bm", "copy + c2p1x1_8_c5_030_2 (adapter)", "c2p_vga_030 (no copy)")

PREAMBLE = """set pagination off
set confirm off
break plat_exit
commands
  silent
  printf "XWING_PERF_EXIT\\n"
  quit 1
end
break *rt_stop
commands
  silent
  x/s *(char **)($sp+4)
  quit 1
end
"""

RECORD = PREAMBLE + """break amiga_script_mark
continue
delete $bpnum
printf "WINDOW_MARK field %u presents %u\\n", amiga_frames, amiga_presents
set $win = *(unsigned *)&rt_guest - 0xa0000
break *FLT_1B7D2
break *plat_present
break *c2p_vga_030
break amiga_display_queued
set $n = 0
set $base = 0
set $checks = 0
set $done = -1
while $n < @FRAMES@
  continue
  if $pc == (long)&FLT_1B7D2
    printf "F\\n"
    set $n = $n + 1
  else
    if $pc == (long)plat_present
      if *(unsigned *)($sp + 4) != $win
        printf "XWING_RECORD_WINDOW %x\\n", *(unsigned *)($sp + 4)
        quit 1
      end
      set $r = *(unsigned *)($sp + 8)
      set $k = *(int *)($sp + 12)
      printf "P %d\\n", $k
      set $i = 0
      while $i < $k
        printf "R %d %d %d %d\\n", *(unsigned short *)($r + 8 * $i), *(unsigned short *)($r + 8 * $i + 2), *(unsigned short *)($r + 8 * $i + 4), *(unsigned short *)($r + 8 * $i + 6)
        set $i = $i + 1
      end
    else
      if $pc == (long)c2p_vga_030
        set $o = $win + 1 - *(unsigned *)($sp + 4)
        set $base = *(unsigned *)($sp + 8) - ($o / 320 * 40 + $o % 320 / 8)
        printf "C %d %d %d %d\\n", $o % 320, $o / 320, *(unsigned *)($sp + 12), *(unsigned *)($sp + 16)
      else
        if $base && $n % @EVERY@ == @EVERY@ - 1 && $n != $done
          set $done = $n
          printf "XWING_CHECK %d\\n", $checks
          eval "dump binary memory @OUT@/check%d-window.bin %u %u", $checks, $win - 63999, $win + 1
          eval "dump binary memory @OUT@/check%d-planes.bin %u %u", $checks, $base, $base + 64000
          set $checks = $checks + 1
        end
        set $base = 0
      end
    end
  end
end
printf "XWING_RECORD_OK\\n"
quit 0
"""

RUN = """set pagination off
set confirm off
break bench_done
continue
printf "BENCH_STATUS %u\\n", bench_status
set $i = 0
while $i < @COUNT@
  printf "BENCH %d %u\\n", $i, bench_results[$i]
  set $i = $i + 1
end
printf "XWING_BENCH_OK\\n"
quit 0
"""


def launch(out: Path, fixture: str, exe: Path, elf: Path, seed: Path, args: str, timeout: int) -> list:
    """amiga/debug.sh on the a1200-030 preset, as tools/perf_film.py runs it."""
    run = out / "run"
    run.mkdir(parents=True, exist_ok=True)
    (out / "fixture.gdb").write_text(fixture)
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    env = dict(os.environ, DEBUG_PORT=str(port), FSUAE_PORT_PINNED="1", FSUAE_CLAIM_STRICT="1",
               AMIGA_CPU="68030", AMIGA_SETUP="a1200-030", XWING_ELF=str(elf.resolve()),
               XWING_ARGS=args, XWING_SEED_DIR=str(seed), FSUAE_RUN=os.path.relpath(run, ROOT / "amiga"),
               EXTRA_ARGS="--uae_mmu_model=0")
    for k in ("CPU", "FAST_KB", "FAST_MEMORY"):
        env.pop(k, None)
    with (out / "gdb.log").open("w") as log:
        try:
            subprocess.run([str(ROOT / "amiga/debug.sh"), "", str(out / "fixture.gdb"), str(exe.resolve())],
                           env=env, stdout=log, stderr=subprocess.STDOUT, timeout=timeout, cwd=ROOT / "amiga")
        except subprocess.TimeoutExpired:
            subprocess.run(["bash", "-c", 'source "$1"; fsuae_kill_recorded "$2" fs-uae', "-",
                            str(perf_film.share() / "fsuae_common.sh"), str(run.resolve() / "fsuae.pid")])
            sys.exit(f"c2p_bench: timed out after {timeout} s; see {out / 'gdb.log'}")
    shutil.rmtree(run, ignore_errors=True)
    return (out / "gdb.log").read_text().splitlines()


def record(out: Path) -> int:
    seed = out / "seed"
    seed.mkdir(parents=True, exist_ok=True)
    seeds.place(seeds.files("m17-combat-film"), seed)
    fixture = RECORD.replace("@FRAMES@", str(FRAMES)).replace("@EVERY@", str(EVERY)).replace("@OUT@", str(out))
    lines = launch(out, fixture, ROOT / "amiga/out/XWing.exe",
                   ROOT / "amiga/out/XWing.elf", seed, f"KEYS={perf_film.KEYS}", 7200)
    if "XWING_RECORD_OK" not in lines:
        print("\n".join(lines[-15:]))
        sys.exit(f"c2p_bench record: no window; see {out / 'gdb.log'}")
    events = [x for x in lines if x[:2] in ("P ", "R ", "C ") or x == "F"]
    (out / "events.txt").write_text("\n".join(events) + "\n")
    words, presents, calls, pixels, rects = [], 0, 0, 0, 0
    for e in events:
        f = e.split()
        if f[0] == "P":
            assert rects == 0, e
            rects = int(f[1])
            words += [1, rects]
            presents += 1
        elif f[0] == "R":
            assert rects > 0 and len(f) == 5, e
            words += [int(v) for v in f[1:]]
            rects -= 1
        elif f[0] == "C":
            assert rects == 0, e
            x, y, w, h = map(int, f[1:])
            assert x % 32 == 0 and w % 32 == 0 and 0 < w <= 320 - x and 0 < h <= 200 - y, e
            words += [2, x, y, w, h]
            calls += 1
            pixels += w * h
    assert rects == 0
    words.append(0)
    checked = convert_check(out, sum(1 for x in lines if x.startswith("XWING_CHECK ")))
    (out / "c2p_bench.dat").write_bytes(struct.pack(f">{len(words)}H", *words))
    print(f"recorded {FRAMES} frames: {presents} presents, {calls} conversions, {pixels} pixels "
          f"-> {out / 'c2p_bench.dat'}; {checked}")
    return 0


def convert_check(out: Path, n: int) -> str:
    """The conversion on the Amiga: at each check the back bitmap just converted
    (amiga_display_queued) holds every pixel of the window, as the bitmaps catch up
    on every row changed since their own last conversion; real content required."""
    if n < 2:
        sys.exit(f"c2p_bench record: {n} conversion checks; see {out / 'gdb.log'}")
    for k in range(n):
        window = (out / f"check{k}-window.bin").read_bytes()[::-1]     # pixel o at window - o
        planes = (out / f"check{k}-planes.bin").read_bytes()
        assert len(window) == 64000 and len(planes) == 64000
        colours = len(set(window))
        if colours < 16:
            sys.exit(f"c2p_bench record: check {k} has {colours} colours, not a film frame")
        for o, v in enumerate(window):
            y, x = divmod(o, 320)
            b, bit = y * 40 + x // 8, 7 - (x & 7)
            got = sum(((planes[p * 8000 + b] >> bit) & 1) << p for p in range(8))
            if got != v:
                sys.exit(f"c2p_bench record: check {k}: pixel ({x}, {y}) shows {got:02x}, the window holds {v:02x}")
        (out / f"check{k}-window.bin").unlink()
        (out / f"check{k}-planes.bin").unlink()
    return f"{n} converted frames equal the window"


def bench(workload: Path, out: Path) -> int:
    perf_film.check_emulator()
    seed = out / "seed"
    seed.mkdir(parents=True, exist_ok=True)
    shutil.copy(workload, seed / "c2p_bench.dat")
    count = VARIANTS * PASSES + VARIANTS + 4
    lines = launch(out, RUN.replace("@COUNT@", str(count)), ROOT / "amiga/out/c2p_bench.exe",
                   ROOT / "amiga/out/c2p_bench.elf", seed, "", 1800)
    status = next((int(x.split()[1]) for x in lines if x.startswith("BENCH_STATUS ")), None)
    if "XWING_BENCH_OK" not in lines or status != 1:
        print("\n".join(lines[-15:]))
        sys.exit(f"c2p_bench run: status {status}; see {out / 'gdb.log'}")
    r = [0] * count
    for x in lines:
        if x.startswith("BENCH "):
            _, i, v = x.split()
            r[int(i)] = int(v)
    presents, calls, pixels, rate = r[-4:]
    ms = 1000.0 / rate
    res = {"workload": str(workload), "eclock_hz": rate, "presents": presents, "conversions": calls, "pixels": pixels,
           "frames": FRAMES, "variants": []}
    for v in range(VARIANTS):
        passes = r[v * PASSES:(v + 1) * PASSES]
        full = r[VARIANTS * PASSES + v]
        res["variants"].append({
            "name": NAMES[v], "pass_ticks": passes, "full_ticks": full,
            "ms_per_frame": [round(p * ms / FRAMES, 3) for p in passes],
            "ms_per_frame_median": round(statistics.median(passes) * ms / FRAMES, 3),
            "full_screen_ms": round(full * ms / FULL, 3)})
    (out / "bench.json").write_text(json.dumps(res, indent=1) + "\n")
    print(f"workload: {presents} presents, {calls} conversions, {pixels} pixels over {FRAMES} frames")
    for v in res["variants"]:
        print(f"  {v['name']:38} {v['ms_per_frame_median']:7.3f} ms a frame "
              f"(passes {', '.join(f'{m:.3f}' for m in v['ms_per_frame'])}), "
              f"full screen {v['full_screen_ms']:.3f} ms")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("record")
    r.add_argument("out", type=Path)
    b = sub.add_parser("run")
    b.add_argument("workload", type=Path)
    b.add_argument("out", type=Path)
    args = ap.parse_args()
    out = args.out.resolve()
    if (out / "gdb.log").exists():
        sys.exit(f"{out} already run; never overwrite a measurement")
    return record(out) if args.cmd == "record" else bench(args.workload.resolve(), out)


if __name__ == "__main__":
    sys.exit(main())
