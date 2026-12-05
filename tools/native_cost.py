#!/usr/bin/env python3
"""A native's (or a generated range's) cost per label and per PC from a kept FS-UAE
profile capture (tools/perf_film.py --keep-capture: OUT/profile.bin).

  tools/native_cost.py CAPTURE ELF FIRST_SYMBOL [LAST_SYMBOL] [--top N]

Bins every record whose PC lies in [FIRST_SYMBOL, the end) by the nearest
preceding symbol, the end being the next rt_ entry after LAST_SYMBOL for a native
(FIRST_SYMBOL rt_*: its object's labels up to the next native), else the first
symbol past LAST_SYMBOL, and lists the top PCs with their
disassembly. Shares are of the whole capture's cycle units (tools/profile_tree.py
records). Generated code: FLT_xxxxx symbols, e.g. FLT_22F2C FLT_23219."""
import bisect
import os
import subprocess
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import profile_tree as T  # noqa: E402

cap, elf, first = sys.argv[1], sys.argv[2], sys.argv[3]
last = sys.argv[4] if len(sys.argv) > 4 and not sys.argv[4].startswith("--") else first
top = int(sys.argv[sys.argv.index("--top") + 1]) if "--top" in sys.argv else 40
nm = subprocess.run([os.environ["AMIGA_TOOLCHAIN"] + "/bin/m68k-amiga-elf-objdump", "-t", elf], capture_output=True, text=True, check=True).stdout
syms = []
for line in nm.splitlines():
    parts = line.split()
    if len(parts) >= 4 and ".text" in parts and parts[0].isalnum() and len(parts[0]) == 8:
        try:
            syms.append((int(parts[0], 16), parts[-1]))
        except ValueError:
            pass
syms.sort()
names = [n for _, n in syms]
lo = syms[names.index(first)][0]
li = names.index(last)
# a native ends at the next rt_ entry (its object's labels before it); a generated
# range at the first symbol past LAST_SYMBOL
hi = next(a for a, n in syms[li + 1:] if a > syms[li][0] and
          (n.startswith("rt_") or not first.startswith("rt_")))
inside = [(a, n) for a, n in syms if lo <= a < hi]
total, by_label, by_pc = 0, Counter(), Counter()
starts = [a for a, _ in inside]
for pcs, costs, _ in T.records(cap):
    for pc, c in zip(pcs, costs):
        total += c
        if lo <= pc < hi:
            k = bisect.bisect_right(starts, pc) - 1
            by_label[inside[k][1]] += c
            by_pc[pc] += c
native = sum(by_label.values())
print(f"native {native / total:.2%} of the capture ({hi - lo} bytes, {len(inside)} labels)")
for n, c in by_label.most_common(top):
    print(f"  {c / total:6.2%}  {c / native:6.1%} of native  {n}")
dis = subprocess.run([os.environ["AMIGA_TOOLCHAIN"] + "/bin/m68k-amiga-elf-objdump", "-d", "--no-show-raw-insn",
                      f"--start-address={lo:#x}", f"--stop-address={hi:#x}", elf],
                     capture_output=True, text=True, check=True).stdout
text = {}
for line in dis.splitlines():
    s = line.strip()
    if ":" in s and s.split(":")[0].strip().isalnum():
        try:
            text[int(s.split(":")[0], 16)] = s.split(":", 1)[1].strip()
        except ValueError:
            pass
print("top PCs:")
for pc, c in by_pc.most_common(top):
    k = bisect.bisect_right(starts, pc) - 1
    print(f"  {c / total:6.2%}  {inside[k][1]}+{pc - inside[k][0]:#x}  {text.get(pc, '?')}")
