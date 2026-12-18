#!/usr/bin/env python3
"""Measure complete frame intervals in perf_film flight or hyperspace captures.

Use --scene flight or --scene hyperspace with --keep-capture. Give the ELF
that ran. Flight reports self time in the display and FM-rendering routines.
Hyperspace reports each interval containing the cockpit RLE decoder, with its
decode iterations, REP packets and VRAM tracking cost. PAL fields calibrate
the cycle unit.
"""

import argparse
from collections import Counter
import json
from pathlib import Path
import re
from statistics import mean, median

import numpy as np

import profile_report as profile

FRAME = "FLT_1B7D2"
RLE = "FLT_1ABFE"
PACKET = "FLT_1AC64"
CATEGORIES = ("C2P", "display", "FM render", "VRAM", "RLE", "other")


def category(name, flight):
    if name.startswith("c2p_"):
        return "C2P"
    if name.startswith(("vram_", "rt_vram")):
        return "VRAM"
    if flight:
        if re.match(r"render(?:_|\.|$)|drum_render(?:\.|$)|drum_mix(?:\.|$)", name):
            return "FM render"
        if name == "present" or name.startswith(("rt_video_", "plat_present", "plat_palette", "palette_copper",
                            "amiga_display_", "_ZN12DisplayQueue", "_ZN10CopperList10showBitmap",
                            "_ZN13AmigaHardware13setCopperList", "_ZN5XWing7present",
                            "_ZN5XWing10setPalette", "_ZN5XWing11convertRows", "_ZN5XWing12buildPalette",
                            "_ZN5XWing13verticalBlank", "_ZN5XWing14setPaletteNext",
                            "_ZN5XWing18beginDisplayUpdate", "_ZN5XWing19finishDisplayUpdate")):
            return "display"
    elif re.match(r"FLT_[0-9A-F]{5}", name) and 0x1ABFE <= int(name[4:9], 16) < 0x1AC6E:
        return "RLE"
    return "other"


def measure(directory, elf, objdump):
    run = json.loads((directory / "frames.json").read_text())
    flight = run["scene"] == "flight"
    if run["cpu"] != "68030" or run["scene"] not in {"flight", "hyperspace"}:
        raise ValueError("expected a PAL 68030 flight or hyperspace capture")
    log = (directory / "gdb.log").read_text()
    if log.splitlines().count("XWING_PERF_OK") != 1:
        raise ValueError("missing flight endpoint")
    if flight:
        starts = [int(re.search(r"^PROFILE_START field (\d+)$", log, re.M)[1])]
        captures = [directory / "profile.bin"]
    else:
        ends = re.findall(r"^CAPTURE (\d+) end field (\d+)$", log, re.M)
        starts = [int(end) - 100 for _, end in ends]
        captures = [directory / f"profile-{n}.bin" for n, _ in ends]

    symbols = profile.symbols(objdump, elf)
    addresses = np.array([pc for pc, _ in symbols])
    tags = np.array([CATEGORIES.index(category(name, flight)) for _, name in symbols])
    names = {name: pc for pc, name in symbols}
    frames, field_cycles, current_field = [], [], None
    sums = np.zeros(len(CATEGORIES), dtype=np.int64)
    counts = Counter()
    for start, capture in zip(starts, captures):
        if not capture.exists():
            current_field = None
            continue
        for field, (cycles, _, pcs, costs) in enumerate(profile.decode(capture)["fields"], start):
            field_cycles.append(cycles)
            idx = np.searchsorted(addresses, pcs, side="right") - 1
            groups = np.where((idx >= 0) & (pcs < 0xF80000), tags[idx], len(CATEGORIES) - 1)
            polls = np.flatnonzero(pcs == names[FRAME])
            first = 0
            for last in [*polls, len(pcs)]:
                sums += np.bincount(groups[first:last], weights=costs[first:last],
                                    minlength=len(CATEGORIES)).astype(np.int64)
                for name in (RLE, PACKET):
                    counts[name] += int(np.count_nonzero(pcs[first:last] == names[name]))
                if last != len(pcs):
                    if current_field is not None:
                        frames.append((current_field, field, sums.copy(), counts.copy()))
                    current_field = field
                    sums.fill(0)
                    counts.clear()
                first = last
    if not frames:
        raise ValueError("no complete intervals")
    ms_per_unit = 20 / mean(field_cycles)
    if flight:
        intervals = [sums.sum() * ms_per_unit for _, _, sums, _ in frames]
        print(f"{len(frames)} complete poll intervals: {median(intervals):.2f} ms median, "
              f"{mean(intervals):.2f} ms mean, {min(intervals):.2f}–{max(intervals):.2f} ms")
        for name, cycles in zip(CATEGORIES, np.sum([cost for _, _, cost, _ in frames], axis=0)):
            print(f"{name:12s} {cycles * ms_per_unit / len(frames):6.2f} ms/frame")
    else:
        print("field start-end    ms    decode steps  REP packets  RLE ms  VRAM ms")
        hits = 0
        for start, end, sums, counts in frames:
            if counts[RLE] or counts[PACKET]:
                hits += 1
                print(f"{start:7d}-{end:<7d} {sums.sum()*ms_per_unit:7.2f} {counts[RLE]:9d} "
                      f"{counts[PACKET]:12d} {sums[CATEGORIES.index('RLE')]*ms_per_unit:8.2f} "
                      f"{sums[CATEGORIES.index('VRAM')]*ms_per_unit:8.2f}")
        if not hits:
            raise ValueError("no complete interval with the cockpit decoder")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("out", type=Path)
    ap.add_argument("--elf", type=Path, default=Path("amiga/out/XWing.elf"))
    ap.add_argument("--objdump", default="m68k-amiga-elf-objdump")
    args = ap.parse_args()
    measure(args.out, args.elf, args.objdump)


if __name__ == "__main__":
    main()
