"""`make gen`: translate every in-scope module.

Output per module `build/gen/<module>.ir` (decoded IR listing) and
`build/gen/<module>.s` (68020, Motorola syntax, translator/emit.py), plus
`build/gen/support.s` (flag/BCD helpers) and `build/gen/program.s` (runtime xrefs and
exports, the cell caches, the dispatch table); each .s file an assembly unit of its own
(unit_heads, tools/assemble_gen.py); never edited by hand (G1). Header: generator version, SHA-256 of the inputs (translator sources,
tools/xwing_model.py, annotations/ with prose columns as presence only, the
module file) and of the body.
Alignment pads (R8, emit.align) are sized here: their files are assembled
with vasm and pads grown in two-byte steps until every requested residue
is verified in the assembled object. Nonconvergence fails generation.
Prints the audit (spills, flag materializations, dispatcher exits, stop
sites, return checks) against tests/audit.csv, where a count above its
expected value fails, and the coverage report (G6): executed instruction
starts of the trace corpus as translated / self-modified (D16, the cell
walk) / HLE / unclassified; unclassified ones fail. Writes
build/gen/irq-footprint.csv (translator/irq.py, docs/irq-plan.md I2); a
footprint violation fails generation. A passed proof's outputs are kept in
build/irq-proof by the digest of its inputs (proved): a generation with the same
inputs takes them from there. `--reprove` proves regardless.

Copied from Secret Weapons of the Luftwaffe's translator/gen.py (commit pinned in
manifest/references.tsv) and adapted to X-Wing's names; the IRQ0 footprint proof
(translator/irq.py) is adapted to the music driver's INT 08h handlers.
"""

from __future__ import annotations

import argparse
import hashlib
import os
import pickle
import re
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

import csv
from collections import Counter

from . import cfg, emit, image, irq, support
from .sem import lift

VERSION = "xwing-gen 1 (ir, 68020)"
AUDIT = image.REPO / "tests/audit.csv"
SUPPORT = "support"
POLLS = "poll-points.csv"
OUTLINE = "outline-sites.csv"
FOOTPRINT = "irq-footprint.csv"
PROGRAM = "program"  # assembly root: equates, runtime xrefs, includes, dispatch table
OUT = image.REPO / "build/gen"
POLL_SETS = image.REPO / "build/poll-sets"


def fnv(data: bytes) -> int:
    """FNV-1a, 64 bits (the tracer's and tests/host_run.py's poll-set fingerprint)."""
    h = 0xCBF29CE484222325
    for b in data:
        h = ((h ^ b) * 0x100000001B3) & 0xFFFFFFFFFFFFFFFF
    return h
M = image.M


def inputs_digest(module: str) -> str:
    h = hashlib.sha256(f"driver {image.DRIVER}\0".encode())   # the build's music driver
    files = sorted((image.REPO / "translator").glob("*.py")) + [image.REPO / "tools/xwing_model.py"]
    files += sorted(image.ANNOTATIONS.glob("*.csv"))
    if module not in (SUPPORT, PROGRAM):
        files.append(M.REF / module)
    for f in files:
        h.update(f.relative_to(image.REPO).as_posix().encode() + b"\0")
        h.update(digest_bytes(f))
    return h.hexdigest()


# Prose columns the generator reads only for presence (emit.py: a compute row needs a
# reason and an oracle): their text is digested as present or absent, so editing it
# leaves the generated files fresh.
PROSE = {"hle.csv": ("reason", "oracle")}


def digest_bytes(f) -> bytes:
    cols = PROSE.get(f.name) if f.parent == image.ANNOTATIONS else None
    if not cols:
        return f.read_bytes()
    with f.open(newline="") as fh:
        rows = list(csv.reader(fh))
    at = [rows[0].index(c) for c in cols]
    for r in rows[1:]:
        for i in at:
            if i < len(r):
                r[i] = "1" if r[i] else ""
    return "\n".join("\0".join(r) for r in rows).encode()


PROOF_CACHE = image.REPO / "build/irq-proof"


def proof_key() -> str:
    """The proof's inputs: every module's (the translator sources, tools/xwing_model.py,
    annotations/ with prose as presence, the module files of the build's scope and
    driver) and the lowering's plant switch."""
    from .lower import VRAM_PLANT
    h = hashlib.sha256(f"vram plant {VRAM_PLANT}\0".encode())
    for m in (*image.SCOPE, PROGRAM):
        h.update(f"{m}\0{inputs_digest(m)}\0".encode())
    return h.hexdigest()


class CachedProof:
    """A passed proof's outputs, as stored by proved()."""
    def __init__(self, data: dict):
        self.data = data

    def sync_points(self) -> dict:
        return {(m, o): k for m, o, k in self.data["sync"]}

    def rows(self) -> list[str]:
        return list(self.data["rows"])

    def summary(self) -> str:
        return self.data["summary"] + " (cached)"


def proved(units, cache: Path | None = PROOF_CACHE):
    """irq.prove on the program with loop heads only, with the handler footprint kept
    by footprint_key() if there is one. The outputs of a passed proof are
    kept by proof_key(), the one entry of `cache`; the same key gives them back unproved
    (a pure function of the keyed inputs). A violation stores nothing and fails."""
    import json
    key = proof_key()
    f = cache / f"{key}.json" if cache else None
    if f and f.exists():
        return CachedProof(json.loads(f.read_text()))
    prog = emit.Program(units, sync={})
    fkey = footprint_key(prog)
    held = cache / "handler" / f"{fkey}.pkl" if cache else None
    fp = irq.footprint_of(pickle.loads(held.read_bytes())) if held and held.exists() else None
    p = irq.prove(prog, footprint=fp)
    if held and fp is None:
        keep(held, pickle.dumps(irq.footprint_data(p.handler_fp)))
    if f:
        data = {"sync": [[m, o, k] for (m, o), k in p.sync_points().items()],
                "rows": p.rows(), "summary": p.summary()}
        keep(f, json.dumps(data).encode())
    return p


def keep(f: Path, data: bytes) -> None:
    """`f` the one entry of its directory."""
    f.parent.mkdir(parents=True, exist_ok=True)
    for old in f.parent.glob(f"*{f.suffix}"):
        old.unlink()
    tmp = f.with_suffix(".part")
    tmp.write_bytes(data)
    tmp.replace(f)


# What the handler's footprint (irq.Handler.run, about 320 of the proof's 340 s,
# MEASURED 2026-12-05) reads from outside: the annotations but hle.csv (the HLE hooks it
# passes are taken from the program's rows apart, irq.Proof), the translator sources,
# tools/xwing_model.py, the modules and the build's driver; from the program, its graph
# (graph_digest).
HANDLER_SKIPS = {"hle.csv"}


def footprint_key(prog) -> str:
    from .lower import VRAM_PLANT
    h = hashlib.sha256(f"driver {image.DRIVER}\0vram plant {VRAM_PLANT}\0".encode())
    files = sorted((image.REPO / "translator").glob("*.py")) + [image.REPO / "tools/xwing_model.py"]
    files += [f for f in sorted(image.ANNOTATIONS.glob("*.csv")) if f.name not in HANDLER_SKIPS]
    files += [M.REF / m for m in image.SCOPE]
    for f in files:
        h.update(f.relative_to(image.REPO).as_posix().encode() + b"\0" if f.is_relative_to(image.REPO)
                 else f.name.encode() + b"\0")
        h.update(digest_bytes(f))
    h.update(graph_digest(prog).encode())
    return h.hexdigest()


def graph_digest(prog) -> str:
    """The program's graph as the handler reads it: each unit's instructions, their CS
    and far targets, the successors, return sites, dispatch rows and indirect rows."""
    h = hashlib.sha256()
    for mod in sorted(prog.units):
        u = prog.units[mod]
        h.update(f"{mod}\0".encode())
        h.update(b"".join(struct.pack(">I", o) + u.insns[o].raw for o in sorted(u.insns)))
        h.update(repr(sorted(u.cs.items())).encode())
        h.update(repr(sorted(u.far_targets.items())).encode())
    h.update(repr(sorted(prog.succ.items())).encode())
    h.update(repr(sorted((k, sorted(v)) for k, v in prog.ret_of.items())).encode())
    h.update(repr(sorted(prog.dispatch)).encode())
    h.update(repr(sorted(prog.indirect.items())).encode())
    return h.hexdigest()


def header(module: str, body: bytes) -> bytes:
    return (f"; {VERSION}\n; module {module}\n; inputs {inputs_digest(module)}\n"
            f"; body {hashlib.sha256(body).hexdigest()}\n").encode()


def listing(u: cfg.Unit) -> bytes:
    out = []
    for off in sorted(u.smc_entries):
        out.append(f"; self-modified entry {u.name}+{off:05X} ({u.smc_entries[off]})")
    for off in sorted(u.insns):
        n = u.insns[off]
        out.append(f"{u.name}+{off:05X} {u.cs[off]:04X}:{n.ip:04X} {n.raw.hex():<14} {n}")
        if off in u.manager_calls:
            out.append(f"    ; overlay manager thunk, segment {u.manager_calls[off]}")
        out.extend(f"    {o}" for o in lift(n))
    return ("\n".join(out) + "\n").encode()


VASM = os.environ.get("VASM") or str(Path.home() / ".local/vasmm68k_mot")
PAD_ROUNDS = 64


def symbols(elf: bytes) -> dict[str, int]:
    """Symbol values of a big-endian ELF32 object (section offsets)."""
    shoff, = struct.unpack(">I", elf[32:36])
    shentsize, shnum = struct.unpack(">HH", elf[46:50])
    secs = [struct.unpack(">10I", elf[shoff + k * shentsize:shoff + k * shentsize + 40])
            for k in range(shnum)]
    out = {}
    for sec in (x for x in secs if x[1] == 2):      # SHT_SYMTAB
        strtab = secs[sec[6]][4]
        for k in range(sec[5] // 16):
            name, value = struct.unpack(">II", elf[sec[4] + 16 * k:sec[4] + 16 * k + 8])
            end = elf.index(b"\0", strtab + name)
            out[elf[strtab + name:end].decode()] = value
    return out


def pad(texts: dict[str, list[str]], stats: Counter) -> None:
    """Size the alignment pads (emit.ALIGN) of the module texts in place: assemble,
    set each pad so the label after it lands on its residue, assuming the code
    after it moves with it, and repeat. Grow monotonically: toggling 0/2 can
    oscillate when adding the pad also widens a branch across it. In that
    case four bytes are needed. Never publish unverified final padding."""
    marks, label = [], {}
    for f, lines in texts.items():
        for k, x in enumerate(lines):
            if x.startswith(emit.ALIGN):
                r, label[(f, k)] = x[len(emit.ALIGN):].split()
                marks.append((f, k, int(r)))
    if not marks:
        return
    size = {(f, k): 0 for f, k, _ in marks}
    with tempfile.TemporaryDirectory() as tmp:
        for _ in range(PAD_ROUNDS):
            at = {}
            for f in sorted({f for f, _, _ in marks}):     # each file its own unit
                (Path(tmp) / f).write_text("\n".join(texts[f]) + "\n")
                subprocess.run([VASM, "-quiet", "-m68020", "-Felf", "-x", "-nowarn=62", "-o", "p.o",
                                f], cwd=tmp, check=True)
                at.update(symbols((Path(tmp) / "p.o").read_bytes()))
            shift, off = 0, 0
            for f, k, r in sorted(marks, key=lambda m: at[label[m[:2]]]):
                if (at[label[(f, k)]] + shift) % 4 != r:
                    new = size[(f, k)] + 2
                    shift += new - size[(f, k)]
                    size[(f, k)] = new
                    texts[f][k] = f"\tds.b\t{new}\t; align {r} {label[(f, k)]}"
                    off += 1
            if not off:
                break
        else:
            raise RuntimeError(f"alignment did not converge after {PAD_ROUNDS} assemblies")
    stats["aligned label"] = len(marks)
    stats["alignment missed"] = off


IDENT = re.compile(r"[A-Za-z_]\w*")
DEFINED = re.compile(r"^([A-Za-z_]\w*)(?::|\tequ\t)", re.M)
COMMENT = re.compile(r";[^\n\"]*$", re.M)


def unit_heads(texts: dict[str, list[str]], files: list[str],
               aliases: dict[str, list[str]]) -> None:
    """Make each of `files` (the module files and support.s) an assembly unit of its own,
    in place, as program.s is: vasm assembles them apart and the link puts them in
    `files` order, program.s last (tools/assemble_gen.py); the image is the one
    assembly of program.s including the files in their sections gave (MEASURED,
    2026-12-05: equal loaded sections and symbol values). A file gets the equates, a
    `section` of its own (vasm sizes branches per section; calls between files are
    absolute and relocated), imports of the labels it uses that another file defines or
    the runtime does (program.s's xref) and exports of its labels another file or the
    runtime's natives (emit.WALK_ALIASES) use. program.s gets the imports and exports
    the same way. `aliases`: a file's equates of its labels (emit.Program.unit_aliases),
    after its section line."""
    for f, lines in aliases.items():
        texts[f][:0] = lines
    text = {f: "\n".join(lines) for f, lines in texts.items()}
    defs = {f: set(DEFINED.findall(t)) for f, t in text.items()}
    uses = {f: set(IDENT.findall(COMMENT.sub("", t))) for f, t in text.items()}
    runtime = {x.split("\t")[2] for x in texts["program.s"] if x.startswith("\txref\t")}
    exported = {x.split("\t")[2] for x in texts["program.s"] if x.startswith("\txdef\t")}
    natives = {a for a, _ in emit.WALK_ALIASES}
    for f in (*files, "program.s"):
        others = set().union(*(defs[o] for o in text if o != f))
        used = set().union(*(uses[o] for o in text if o != f))
        imports = sorted((uses[f] - defs[f]) & (others | runtime) - (runtime if f == "program.s" else set()))
        exports = sorted(defs[f] & (used | natives) - exported)
        head = [f"\txref\t{x}" for x in imports] + [f"\txdef\t{x}" for x in exports]
        if f == "program.s":
            at = next(k for k, x in enumerate(texts[f]) if x.startswith("\tsection\t"))
            texts[f][at:at] = head
        else:
            texts[f][:0] = support.equates().rstrip("\n").split("\n") + head + [
                f"\tsection\t.text.{f.split('.')[0].lower()},code"]


def write(out: Path, file: str, module: str, body: bytes) -> None:
    (out / file).write_bytes(header(module, body) + body)


def generate(out: Path, program: emit.Program | None = None) -> tuple[dict[str, cfg.Unit], Counter, dict[str, Counter]]:
    units = program.units if program is not None else cfg.build()
    out.mkdir(parents=True, exist_ok=True)
    # the other driver's build left its module files here (one build directory): moved
    # aside, as a replaced output is (AGENTS.md), so the check sees this build's alone
    for d in image.DRIVERS:
        for f in (out / f"{d}.ir", out / f"{d}.s"):
            if d != image.DRIVER and f.exists():
                (out / ".replaced").mkdir(exist_ok=True)
                f.replace(out / ".replaced" / f.name)
    proof = None
    if program is None:
        # I2/I8: the footprint proof on the program with loop heads only gives the
        # sync points (irq.Proof.sync_points); they are leaders of the generated one
        proof = proved(units)
    prog = program if program is not None else emit.Program(
        units, sync=proof.sync_points() if proof else {})
    total, per = Counter(), {}
    files: list[str] = []
    texts: dict[str, list[str]] = {}
    for name, u in units.items():
        if not u.insns and not u.smc_entries:
            continue  # no code in scope
        write(out, f"{name}.ir", name, listing(u))
        lines, stats = prog.module_text(name)
        texts[f"{name}.s"] = lines
        files.append(f"{name}.s")
        per[name] = stats
        total.update(stats)
    files.append("support.s")
    texts["support.s"] = support.HELPERS.rstrip("\n").split("\n")
    texts["program.s"] = (support.equates() + prog.program_text()).rstrip("\n").split("\n")
    unit_heads(texts, files, {f"{m}.s": prog.unit_aliases(m) for m in per})
    pads = Counter()
    pad(texts, pads)
    total.update(pads)
    for f in files:
        module = SUPPORT if f == "support.s" else f.removesuffix(".s")
        write(out, f, module, ("\n".join(texts[f]) + "\n").encode())
    write(out, "program.s", PROGRAM, ("\n".join(texts["program.s"]) + "\n").encode())
    # the state-block equates for the native compute rows (compute_native.s)
    write(out, "equates.i", PROGRAM, support.equates().encode())
    # D8/I8 sync points for the reference tracer (XWING_POLLS): DOSBox-X takes
    # hardware interrupts only there, so the host can replay them exactly
    polls = ("module,offset,kind\n" + "".join(
        f"{m},0x{o:05x},{prog.sync[(m, o)]}\n" for m, o in sorted(prog.loop_heads))).encode()
    (out / POLLS).write_bytes(polls)
    # every poll set written, by its fingerprint (tests/host_run.py poll_problems: a
    # reference recorded with another set stands where its run reached no point that
    # differs)
    POLL_SETS.mkdir(parents=True, exist_ok=True)
    (POLL_SETS / f"{fnv(polls):016x}.csv").write_bytes(polls)
    # R27 sites for tools/outline_sites.py: jcc, its fall-through range, target,
    # the instruction after whose run the range goes
    (out / OUTLINE).write_text("label,first,last,target,ends,place,outlined\n" + "".join(
        f"{lab},{a},{b},{t},{int(e)},{pl},{int(on)}\n"
        for lab, (a, b, t, e, pl, on) in sorted(prog.outline_sites.items())))
    if proof is not None:
        # I2: the IRQ0 handler's footprint and every main-code access classified
        # against it (translator/irq.py); a violation fails generation
        (out / FOOTPRINT).write_text("kind,class,first,last,access,where\n"
                                     + "".join(r + "\n" for r in proof.rows()))
        print(proof.summary())
    return units, total, per


AUDITED = ("spill", "full-flag materialization", "PF store", "AF store", "dispatcher exit",
           "stop_unknown site")


def audit(total: Counter, per: dict[str, Counter]) -> int:
    with AUDIT.open() as f:
        rows = list(csv.DictReader(f))
    # a row naming the build's driver replaces the shared row of its counter
    expected = {r["counter"]: (int(r["expected"]), r["reason"]) for r in rows if not r["driver"]}
    expected.update({r["counter"]: (int(r["expected"]), r["reason"]) for r in rows
                     if r["driver"] == image.DRIVER})
    cols = ("guest instructions", "68k lines", "CCR fused", "flag store", "flag merge",
            "flag load", "return check", "dispatcher exit", "stop_unknown site")
    print(f"{'module':13}" + "".join(f"{c.split()[0][:10]:>11}" for c in cols))
    for name, st in per.items():
        print(f"{name:13}" + "".join(f"{st[c]:11}" for c in cols))
    bad = 0
    for c in sorted(set(AUDITED) | set(expected)):
        want, why = expected.get(c, (0, "not in tests/audit.csv"))
        got = total[c]
        mark = "FAIL" if got > want else "ok" if got == want else "below (update tests/audit.csv)"
        bad += got > want
        print(f"audit {c:28} {got:7} expected {want:7} {mark}: {why}")
    return bad


def coverage(units: dict[str, cfg.Unit]) -> int:
    traces = M.runs()
    executed = M.executed(traces)
    smc = image.smc_regions()
    hle = image.rows("hle.csv")
    print(f"{'module':13} {'executed':>9} {'translated':>10} {'self-mod':>9} {'HLE':>5} {'unclass':>8}")
    bad = 0
    for name, u in units.items():
        starts = executed.get(name, set())
        tr = sm = hl = un = 0
        for off in starts:
            if any(lo <= off <= hi for lo, hi in smc.get(name, ())):
                sm += 1
            elif any(r["module"] == name and int(r["first"], 16) <= off <= int(r["last"], 16)
                     for r in hle):
                hl += 1
            elif off in u.insns:
                tr += 1
            else:
                un += 1
        bad += un
        if starts:
            print(f"{name:13} {len(starts):9} {tr:10} {sm:9} {hl:5} {un:8}")
    print(f"HLE table entries: {len(hle)}; traces: {len(traces)} (counts are instruction starts)")
    return bad


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=OUT)
    ap.add_argument("--no-coverage", action="store_true")
    ap.add_argument("--reprove", action="store_true", help="prove the IRQ0 footprint, cache or not")
    args = ap.parse_args()
    if args.reprove:
        for old in PROOF_CACHE.glob("*.json"):
            old.unlink()
    units, total, per = generate(args.out)
    failed = audit(total, per)
    if args.no_coverage:
        return 1 if failed else 0
    bad = coverage(units)
    if bad:
        print(f"{bad} executed instructions unclassified")
    return 1 if bad or failed else 0


if __name__ == "__main__":
    sys.exit(main())
