#!/usr/bin/env python3
"""Two native entry recordings of the same hits, compared (tools/compute_oracle.py load_entry).

  compare_entries.py DIR_A DIR_B [--dead N] [--snaps NAME,...]

DIR_A and DIR_B are entry traces (.../native-TAG-MILESTONE/trace), for example a DOSBox
one (tools/native_entries.py) and a host lockstep one (tests/host_run.py --entries).
Every snap-entryK of A is compared with B's (--snaps: A's snapshots of these names, in
order, with B's snap-entry0, 1, ...; e.g. a reference's milestone snapshots against host
entries recorded at the same trigger and hits): all registers, of FLAGS TF, IF and DF
(LOCKSTEP_FLAGS; differing arithmetic flags are reported), and every
RAM byte both capture outside both's holes. Bytes in the N bytes below SS:SP (dead
stack, default 0x400) are counted apart: the host's runtime keeps its own data there
(tests/host_run.py masks them) and the original never reads them unwritten (the IRQ0
proof), and so are the bytes a host entry lists as stored from dead stack (host.json
dead_stored: lockstep exempts them). Exit 1 if a register or a byte outside the dead stack differs, or an entry is
missing.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import compute_oracle as O  # noqa: E402

FLAGS_DEFINED = 0x0FD5      # CF PF AF ZF SF TF IF DF OF
# the flags held as state, not computed: TF, IF, DF; the generated code computes the
# arithmetic flags only where they are live (translator flag liveness) and host lockstep
# compares none of them, so a host entry's are the guest's only where its code reads them
LOCKSTEP_FLAGS = 0x0700


def ranges(addrs):
    out = []
    for a in addrs:
        if out and out[-1][1] == a:
            out[-1][1] = a + 1
        else:
            out.append([a, a + 1])
    return out


def compare(a: Path, b: Path, dead: int) -> list[str]:
    ram_a, regs_a = O.load_entry(a)
    ram_b, regs_b = O.load_entry(b)
    problems = []
    for r in sorted(regs_a):
        va, vb = regs_a[r], regs_b[r]
        if r == "flags":
            if (va ^ vb) & FLAGS_DEFINED & ~LOCKSTEP_FLAGS:
                print(f"{a.name}: FLAGS {va:04x} vs {vb:04x}: arithmetic flags differ (not compared)")
            va, vb = va & LOCKSTEP_FLAGS, vb & LOCKSTEP_FLAGS
        if va != vb:
            problems.append(f"register {r}: {va:04x} vs {vb:04x}")
    n = min(ram_a.captured_bytes, ram_b.captured_bytes)
    holes = list(ram_a.holes) + list(ram_b.holes)
    sp = regs_a["ss"] * 16 + regs_a["sp"]
    differ = [x for x in range(n) if ram_a[x] != ram_b[x]
              and not any(lo <= x < hi for lo, hi, _ in holes)]
    stored = set()
    for p in (a, b):
        if (p / "host.json").exists():
            import json
            stored |= {x for lo, hi in json.loads((p / "host.json").read_text()).get("dead_stored", ())
                       for x in range(lo, hi)}
    below = [x for x in differ if sp - dead <= x < sp]
    from_dead = [x for x in differ if x in stored and not sp - dead <= x < sp]
    other = [x for x in differ if not sp - dead <= x < sp and x not in stored]
    print(f"{a.name}: registers {'equal' if not problems else 'differ'}; {n} bytes compared, "
          f"{len(differ)} differ: {len(below)} in the {dead:#x} below SS:SP, {len(from_dead)} "
          f"stored from dead stack (host lockstep exempts them), {len(other)} elsewhere")
    for lo, hi in ranges(other)[:12]:
        problems.append(f"RAM {lo:05X}..{hi - 1:05X}: {ram_a[lo:hi][:8].hex()} vs {ram_b[lo:hi][:8].hex()}")
    return problems


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("a", type=Path)
    ap.add_argument("b", type=Path)
    ap.add_argument("--dead", type=lambda v: int(v, 0), default=0x400)
    ap.add_argument("--snaps", help="A's snapshot names, paired with B's snap-entry0, 1, ...")
    args = ap.parse_args()
    if args.snaps:
        snaps = [args.a / f"snap-{n}" for n in args.snaps.split(",")]
    else:
        snaps = sorted(args.a.glob("snap-entry*"), key=lambda p: int(p.name.removeprefix("snap-entry")))
    if not snaps:
        raise SystemExit(f"{args.a}: no snap-entry*")
    bad = 0
    for k, s in enumerate(snaps):
        other = args.b / f"snap-entry{k}"
        if not other.exists():
            print(f"{other.name}: missing in {args.b}")
            bad += 1
            continue
        problems = compare(s, other, args.dead)
        for p in problems:
            print(f"  {p}")
        bad += bool(problems)
    print(f"entries: {len(snaps) - bad} of {len(snaps)} equal")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
