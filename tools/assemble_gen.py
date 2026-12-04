"""The generated program's object: each file of a generation its own vasm unit, one
relocatable object of them all.

  python3 tools/assemble_gen.py GEN OUT.o [VASM FLAGS ...]

GEN is a generation (`make gen`'s build/gen, or a variant's: tests/rep_replay.py,
tools/cost_meter.py). Its module files, support.s and program.s are assembly units of
their own (gen.py unit_heads); each is assembled with `-m68020 -Felf -x -nowarn=62`
and the flags given, in parallel, and the objects are combined in link order (the
modules in image.SCOPE order, support.s, program.s) with `ld -r` into OUT.o, the
program.o the host and Amiga links take. The image is the one assembly of a program.s
including the files gave (MEASURED, 2026-12-05: equal loaded sections and symbol
values, host and Amiga).

An object is kept in build/asm-cache by the SHA-256 of what vasm reads: the unit's
text after its G1 header (comments), the flags and the vasm binary. A unit whose text
is unchanged is not assembled again: a change to one module reassembles that module
(FRONTEND.OVL.s is most of the time: 42.8 of about 50 s, MEASURED 2026-12-05). The
cache keeps the newest KEEP objects per unit.
"""

from __future__ import annotations

import hashlib
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from translator import gen, image  # noqa: E402

CACHE = image.REPO / "build/asm-cache"
KEEP = 4            # per unit: the host's and the Amiga's flags, and the build before
HEADER_LINES = 4    # gen.header: generator, module, inputs, body (comments)
BASE = ["-quiet", "-m68020", "-Felf", "-x", "-nowarn=62"]


def units(gen_dir: Path) -> list[Path]:
    """The generation's assembly units in link order."""
    mods = [gen_dir / f"{m}.s" for m in image.SCOPE if (gen_dir / f"{m}.s").exists()]
    out = mods + [gen_dir / "support.s", gen_dir / "program.s"]
    missing = [p.name for p in out if not p.exists()]
    if missing:
        raise SystemExit(f"{gen_dir}: no {', '.join(missing)}")
    return out


def tool_digest(path: str) -> str:
    return hashlib.sha256(Path(shutil.which(path) or path).read_bytes()).hexdigest()


def sections(obj: Path) -> list[str]:
    """An ELF32 (big-endian) object's allocated sections, in order."""
    e = obj.read_bytes()
    shoff, = struct.unpack(">I", e[32:36])
    shentsize, shnum, shstrndx = struct.unpack(">HHH", e[46:52])
    hdr = [struct.unpack(">10I", e[shoff + k * shentsize:shoff + (k + 1) * shentsize][:40])
           for k in range(shnum)]
    names = hdr[shstrndx][4]
    out = []
    for h in hdr:
        if h[2] & 2:                # SHF_ALLOC
            out.append(e[names + h[0]:e.index(b"\0", names + h[0])].decode())
    return out


def default_ld() -> str:
    return str(Path(os.environ.get("AMIGA_TOOLCHAIN") or Path.home() / ".local/opt")
               / "bin/m68k-amiga-elf-ld")


def link(ld: str, objs: list[Path], out: Path) -> None:
    """`ld -r` of the objects, their sections in link order: without a script ld -r
    puts a `.text` (program.s's) before the modules' sections."""
    part = out.with_suffix(f".{os.getpid()}.part")
    script = out.with_suffix(f".{os.getpid()}.ld")
    names = list(dict.fromkeys(n for o in objs for n in sections(o)))
    script.write_text("SECTIONS {\n" + "".join(f"  {n} 0 : {{ *({n}) }}\n" for n in names) + "}\n")
    try:
        subprocess.run([ld, "-r", "-T", str(script), "-o", str(part), *map(str, objs)], check=True)
    finally:
        script.unlink(missing_ok=True)
    part.replace(out)


def key(unit: Path, flags: list[str], vasm: str) -> str:
    text = unit.read_bytes().split(b"\n", HEADER_LINES)
    if len(text) <= HEADER_LINES or not all(x.startswith(b";") for x in text[:HEADER_LINES]):
        raise SystemExit(f"{unit}: no generator header")
    h = hashlib.sha256(vasm.encode() + b"\0")
    h.update("\0".join(BASE + flags).encode() + b"\0")
    h.update(text[HEADER_LINES])
    return h.hexdigest()


def assemble(gen_dir: Path, out: Path, flags: list[str], vasm: str | None = None,
             ld: str | None = None, cache: Path = CACHE, jobs: int | None = None) -> dict:
    vasm = vasm or os.environ.get("VASM") or gen.VASM
    ld = ld or default_ld()
    jobs = jobs or max(1, (os.cpu_count() or 2) // 2)    # half the cores (AGENTS.md)
    vasm_id = tool_digest(vasm)
    todo = units(gen_dir)
    keys = {u: key(u, flags, vasm_id) for u in todo}
    objs = {u: cache / u.stem / f"{keys[u]}.o" for u in todo}
    report = {}
    out.parent.mkdir(parents=True, exist_ok=True)
    own = Path(tempfile.mkdtemp(prefix=f".{out.name}.", dir=out.parent))
    mine = {u: own / f"{k}.o" for k, u in enumerate(todo)}

    def build(u: Path) -> None:
        # a hard link of the cached object: another build's pruning cannot take it
        o = objs[u]
        try:
            os.link(o, mine[u])
            os.utime(o)             # newest first for the pruning
            report[u.name] = "cached"
            return
        except FileNotFoundError:
            pass
        o.parent.mkdir(parents=True, exist_ok=True)
        t = time.monotonic()
        subprocess.run([vasm, *BASE, *flags, "-o", str(mine[u]), u.name], cwd=gen_dir, check=True)
        part = o.with_suffix(f".{os.getpid()}.part")
        os.link(mine[u], part)
        part.replace(o)             # whole or absent: parallel builds share the cache
        report[u.name] = f"{time.monotonic() - t:.1f} s"

    try:
        with ThreadPoolExecutor(min(jobs, len(todo))) as ex:
            list(ex.map(build, todo))
        link(ld, [mine[u] for u in todo], out)
    finally:
        shutil.rmtree(own)
    for u in todo:
        old = sorted(objs[u].parent.glob("*.o"), key=lambda p: p.stat().st_mtime, reverse=True)
        for p in old[KEEP:]:
            p.unlink(missing_ok=True)
    return report


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print(__doc__)
        return 2
    report = assemble(Path(argv[0]), Path(argv[1]).resolve(), argv[2:])
    print("assembled: " + ", ".join(f"{n} {r}" for n, r in report.items()))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
