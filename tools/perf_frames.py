#!/usr/bin/env python3
"""Per-frame costs of a multi-capture perf_film run (`tools/perf_film.py --scene hyperspace
--keep-capture`): each frame, from one visit of the flight's frame label FLT_1B7D2 to the
next, with its fields, its cycle units, the shares of the scanline walk
(src/runtime/compute_walk.s), the C2P, the generated FLIGHT code, the VRAM write tracking
and the span sorts (src/runtime/compute_spans.s), and the walk's counts: lines (visits of
w22780), spans emitted (w22DDF), fills (sw_fill) and background copies (sw_copy). The
capture's start field is read from OUT/gdb.log's CAPTURE lines. Captures may be missing (a
run that kept only some, for the disk): a frame across a missing one is left out.

    tools/perf_frames.py OUT [--elf amiga/out/XWing.elf] [--min-spans N]

--min-spans N also prints, over the frames with at least N spans (and under 20 fields),
cycle units per span: the frame's, the walk's and the VRAM tracking's (docs/perf-method.md
step 35).
"""
import argparse, bisect, glob, re, sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import numpy as np  # noqa: E402
import profile_report as P  # noqa: E402

COUNTED = ["w22780", "w22DDF", "sw_fill", "sw_copy", "FLT_1B7D2"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out", type=Path)
    ap.add_argument("--elf", default=str(ROOT / "amiga/out/XWing.elf"))
    ap.add_argument("--min-spans", type=int)
    args = ap.parse_args()
    ends = [int(m) for m in re.findall(r"CAPTURE \d+ end field (\d+)", (args.out / "gdb.log").read_text())]
    caps = sorted(args.out.glob("profile-*.bin"), key=lambda p: int(p.stem.split("-")[1]))
    if not ends or not caps or any(int(p.stem.split("-")[1]) > len(ends) for p in caps):
        sys.exit("perf_frames: no CAPTURE lines or no captures (--keep-capture)")
    syms = sorted(P.symbols("m68k-amiga-elf-objdump", args.elf))
    addrs = [a for a, _ in syms]
    by = {n: a for a, n in syms}
    src = {}
    for f in glob.glob(str(ROOT / "src/runtime/*.s")) + glob.glob(str(ROOT / "src/platform/amiga/*.s")):
        for lab in re.findall(r"^([A-Za-z_][A-Za-z0-9_]*):", open(f).read(), re.M):
            src.setdefault(lab, Path(f).name)

    def group(pc):
        i = bisect.bisect_right(addrs, pc) - 1
        if i < 0 or pc >= 0xF80000:
            return "outside"
        n = syms[i][1]
        if n.startswith("c2p_"):
            return "c2p"
        if n.startswith("FLT_"):
            return "FLT"
        if n.startswith(("vram_", "rt_vram")):
            return "vram"
        return {"compute_walk.s": "walk", "compute_spans.s": "spans"}.get(src.get(n), "other")

    fields = []
    where = []  # each field's (capture, field number)
    for cap in caps:
        k = int(cap.stem.split("-")[1])
        for j, (cycles, idle, pcs, cost) in enumerate(P.decode(cap)["fields"]):
            where.append((k, ends[k - 1] - 100 + j))
            pcs = np.asarray(pcs)
            u, inv = np.unique(pcs, return_inverse=True)
            g = Counter()
            for a, v in zip(u.tolist(), np.bincount(inv, weights=np.asarray(cost)).tolist()):
                g[group(a)] += v
            fields.append((cycles, g, {n: int((pcs == by[n]).sum()) for n in COUNTED}))
    marks = [i for i, (_, _, c) in enumerate(fields) for _ in range(c["FLT_1B7D2"])]
    print("field  len   Mcyc  walk%  c2p%  FLT%  vram% spans%  lines  spans  fills copies")
    sel = []
    for a, b in zip(marks, marks[1:]):
        if b == a or where[b][1] - where[a][1] != b - a:  # (a missing capture between)
            continue
        cy = sum(fields[i][0] for i in range(a, b))
        g, c = Counter(), Counter()
        for i in range(a, b):
            g.update(fields[i][1])
            c.update(fields[i][2])
        pct = {k: 100 * g[k] / cy for k in ("walk", "c2p", "FLT", "vram", "spans")}
        print(f"{where[a][1]:5d} {b - a:4d} {cy / 1e6:6.2f} {pct['walk']:6.1f} {pct['c2p']:5.1f} {pct['FLT']:5.1f} "
              f"{pct['vram']:5.1f} {pct['spans']:5.1f} {c['w22780']:6d} {c['w22DDF']:6d} {c['sw_fill']:5d} {c['sw_copy']:6d}")
        if args.min_spans is not None and c["w22DDF"] >= args.min_spans and b - a < 20:
            sel.append((cy, g["walk"], g["vram"], c["w22DDF"]))
    if sel:
        sp = sum(s[3] for s in sel)
        print(f"{len(sel)} frames of {args.min_spans}+ spans, {sp / len(sel):.0f} spans a frame: per span the frame "
              f"{sum(s[0] for s in sel) / sp:.0f}, the walk {sum(s[1] for s in sel) / sp:.0f}, "
              f"the VRAM tracking {sum(s[2] for s in sel) / sp:.0f} cycle units")


if __name__ == "__main__":
    main()
