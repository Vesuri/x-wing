#!/usr/bin/env python3
"""Census 32-pixel groups on the PAL 040 intro image (docs/perf-method.md).

Generate a read-only GDB fixture with `--dos TRACE`, then run it against
the intro-phase image with the Sound Blaster FASTYES configuration.
Run with the same output directory and no --dos to check the capture.
The breakpoints are a census, so their run supplies no timing figures.
"""
import argparse
from collections import Counter, defaultdict
from pathlib import Path
import re

import intro_timing as intro

ROOT = Path(__file__).resolve().parents[1]
WINDOWS = {
    "Turkana": (961, 969), "TIE": (1422, 1430), "Ackbar": (1576, 1584),
    "Hangar": (1686, 1694), "Launch": (1802, 1811),
}


def prepare(out, trace):
    _, copies, _ = intro.read_dos(trace)
    anchors = intro.anchors(copies)
    ranges = {name: (anchors[a - 2], anchors[b - 1]) for name, (a, b) in WINDOWS.items()}
    selected = " || ".join(f"($copy >= {a} && $copy < {b})" for a, b in ranges.values())
    after = " || ".join(f"($copy > {a} && $copy <= {b})" for a, b in ranges.values())
    relative = out.relative_to(ROOT)
    if not re.fullmatch(r"tmp/[\w./-]+", str(relative), re.ASCII):
        raise ValueError("capture must use a simple path below tmp/")
    out.mkdir(parents=True)
    (out / "fixture.gdb").write_text(f"""set pagination off
set confirm off
set may-write-memory off
break *rt_stop
commands
  silent
  x/s *(char **)($sp+4)
  quit 1
end
break *intro_copy_point
commands
  silent
  set $copy = intro_copy_count
  if $copy >= {max(b for _, b in ranges.values()) + 2}
    printf "C2P_GROUPS_OK\\n"
    quit 0
  end
  if {selected}
    set $point = *(unsigned *)($sp+4)
    set $end = *(char **)&rt_guest - 0xa0000 + 1
    eval "dump binary memory ../{relative}/copy-%u-%u.bin %lu %lu", $copy + 1, $point / 2, (unsigned long)($end-64000), (unsigned long)$end
  end
  continue
end
set $publication = 0
break *amiga_display_queued
commands
  silent
  set $copy = intro_copy_count
  if {after}
    set $pixels = 'observer.c'::conversion.pixels
    if $pixels
      set $display = XWing::application->display
      set $back = $display->queue.pending
      if $back < 0 || $back > 1
        printf "C2P_GROUPS invalid queue slot %d\\n", $back
        quit 1
      end
      set $bitmap = $display->queue.bitmap[$back]
      if $bitmap > 1
        printf "C2P_GROUPS invalid bitmap %u\\n", $bitmap
        quit 1
      end
      set $end = *(char **)&rt_guest - 0xa0000 + 1
      set $start = $display->screen[$bitmap]
      eval "dump binary memory ../{relative}/vga-%u.bin %lu %lu", $publication, (unsigned long)($end-64000), (unsigned long)$end
      eval "dump binary memory ../{relative}/planar-%u.bin %lu %lu", $publication, (unsigned long)$start, (unsigned long)($start+64000)
      printf "CONVERT_PIXELS %u %u %u\\n", $copy, $bitmap, $pixels
      printf "PLANAR_GROUPS %u %u\\n", $publication, $bitmap
      set $publication = $publication + 1
    end
  end
  continue
end
continue
quit 1
""")
    (out / "windows.txt").write_text("".join(f"{name} {a+1} {b}\n" for name, (a, b) in ranges.items()))


def frame(path):
    data = path.read_bytes()
    if len(data) != 64000:
        raise ValueError(f"{path}: incomplete VGA or bitplane capture")
    return data


def check_planar(out, publication):
    vga = frame(out / f"vga-{publication}.bin")[::-1]
    planar = frame(out / f"planar-{publication}.bin")
    for plane in range(8):
        expected = bytes(sum(((vga[i + k] >> plane) & 1) << (7-k) for k in range(8))
                         for i in range(0, 64000, 8))
        if planar[plane * 8000:(plane + 1) * 8000] != expected:
            raise ValueError(f"publication {publication}: plane {plane} differs from guest VGA")
    return vga


def changed_groups(before, after):
    return sum(before[i:i+32] != after[i:i+32] for i in range(0, 64000, 32))


def report(out):
    log = (out / "gdb.log").read_text()
    if log.splitlines().count("C2P_GROUPS_OK") != 1:
        raise ValueError("capture did not reach the last selected window")
    publications = []
    bitmap_checks = Counter()
    pending = None
    for line in log.splitlines():
        if line.startswith("CONVERT_PIXELS "):
            copy, bitmap, pixels = map(int, line.split()[1:])
            if pending or bitmap not in {0, 1} or not 0 < pixels <= 64000 or pixels % 32:
                raise ValueError(f"copy {copy}: invalid publication extent")
            pending = (copy, bitmap, pixels // 32)
        elif line.startswith("CONVERT_GROUPS "):
            copy, bitmap, width, height, offset = map(int, line.split()[1:])
            if (not width or width % 32 or not height or offset < 0 or offset % 4 or
                    offset % 40 + width // 8 > 40 or offset // 40 + height > 200):
                raise ValueError(f"copy {copy}: invalid conversion extent")
            if pending and pending[:2] != (copy, bitmap):
                raise ValueError(f"copy {copy}: conversion changed copy or bitmap before publication")
            pending = (copy, bitmap, width * height // 32 + (pending[2] if pending else 0))
        elif line.startswith("PLANAR_GROUPS "):
            publication, bitmap = map(int, line.split()[1:])
            if not pending or bitmap != pending[1] or publication != len(publications):
                raise ValueError(f"publication {publication}: missing or mismatched conversion")
            publications.append((*pending, check_planar(out, publication)))
            bitmap_checks[bitmap] += 1
            pending = None
    if pending:
        raise ValueError("capture ended with an unpublished conversion")
    if set(bitmap_checks) != {0, 1}:
        raise ValueError("need positive comparisons of both bitmaps")
    print(f"Planar output matches guest VGA in bitmaps 0 and 1 ({bitmap_checks[0]}, {bitmap_checks[1]} publishes)")
    for line in (out / "windows.txt").read_text().splitlines():
        name, first, last = line.split()
        first, last = int(first), int(last)
        changed = 0
        converted = Counter()
        for copy in range(first, last + 1):
            before = frame(out / f"copy-{copy}-0.bin")
            after = frame(out / f"copy-{copy}-1.bin")
            changed += changed_groups(before, after)
        prior = {}
        ages = defaultdict(Counter)
        for copy, bitmap, groups, vga in publications:
            if not first <= copy <= last:
                continue
            converted[bitmap] += groups
            last_update = prior.get(bitmap)
            prior[bitmap] = (copy, vga)
            if last_update:
                prior_copy, prior_vga = last_update
                ages[copy - prior_copy].update(publishes=1, converted=groups,
                                               changed=changed_groups(prior_vga, vga))
        if not changed or not converted:
            raise ValueError(f"{name}: no changed or converted groups")
        print(f"{name:8} {last-first+1:3} copies {changed:6} changed "
              f"{converted[0]:6} bitmap 0 {converted[1]:6} bitmap 1")
        for age, counts in sorted(ages.items()):
            print(f"  {age:2} copies since conversion: {counts['publishes']:2} publications, "
                  f"{counts['changed']:5} different groups, {counts['converted']:5} converted")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("--dos", type=Path)
    args = parser.parse_args()
    if args.dos:
        prepare(args.out.resolve(), args.dos)
    else:
        report(args.out)


if __name__ == "__main__":
    main()
