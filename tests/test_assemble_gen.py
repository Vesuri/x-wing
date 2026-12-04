"""tools/assemble_gen.py: a generation's units assembled apart, kept by what vasm reads,
combined in link order.

On a small generation of the build's file names (each a unit as gen.py unit_heads
writes them: one module calls another's label, program.s has the program's `.text`
and `.bss`, one module assembles a word under XWING_SYNC only):
- the combined object has the units' sections in link order, `.text` and `.bss` last;
- assembled again, every unit comes from the cache and the object is the same bytes;
- a unit whose G1 header alone changed comes from the cache;
- a module whose text changed is assembled, alone, and the object has its new size;
- other flags assemble every unit again, and XWING_SYNC's word is in the object;
- the cache keeps at most KEEP objects per unit.
`--sabotage`: a key ignoring the unit's text, a key ignoring the flags and a link
without the section order must each be caught.
"""

from __future__ import annotations

import hashlib
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT))
import assemble_gen as A  # noqa: E402
from translator import image  # noqa: E402


def header(n: int) -> str:
    return f"; xwing-gen test\n; module m\n; inputs {n}\n; body {n}\n"


def write(gen: Path, n: int = 0, extra: int = 0) -> None:
    mods = list(image.SCOPE)
    for k, m in enumerate(mods):
        callee = f"L{(k + 1) % len(mods)}"
        body = [f"\txref\t{callee}", f"\txdef\tL{k}", f"\tsection\t.text.m{k},code", f"L{k}:",
                f"\tjsr {callee}", "\tifd XWING_SYNC", "\tdc.w\t$4e71", "\tendc", "\trts"]
        if k == 1:
            body[-1:-1] = ["\tnop"] * extra
        (gen / f"{m}.s").write_text(header(n) + "\n".join(body) + "\n")
    (gen / "support.s").write_text(header(n) + "\tsection\t.text.support,code\nS0:\trts\n")
    (gen / "program.s").write_text(header(n) + "\txref\tL0\n\tsection\t.text,code\n"
                                   "P0:\tdc.l\tL0\n\tsection\t.bss,bss\nB0:\tds.b\t16\n")


def sizes(obj: Path) -> dict:
    objdump = Path(A.default_ld()).with_name("m68k-amiga-elf-objdump")
    out = subprocess.run([str(objdump), "-h", str(obj)], capture_output=True, text=True, check=True).stdout
    return {f[1]: int(f[2], 16) for f in (x.split() for x in out.splitlines())
            if len(f) > 2 and f[0].isdigit()}


def check() -> None:
    mods = list(image.SCOPE)
    with tempfile.TemporaryDirectory(prefix="assemble-gen-") as d:
        d = Path(d)
        gen, cache, out = d / "gen", d / "cache", d / "out" / "program.o"
        gen.mkdir()
        write(gen)
        r = A.assemble(gen, out, [], cache=cache)
        assert all(v != "cached" for v in r.values()), ("a first assembly cached", r)
        order = A.sections(out)
        want = [f".text.m{k}" for k in range(len(mods))] + [".text.support", ".text", ".bss"]
        assert order == want, ("sections out of link order", order)
        first = out.read_bytes()

        r = A.assemble(gen, out, [], cache=cache)
        assert set(r.values()) == {"cached"}, ("unchanged units assembled", r)
        assert out.read_bytes() == first, "the same units gave another object"

        write(gen, n=1)
        r = A.assemble(gen, out, [], cache=cache)
        assert set(r.values()) == {"cached"}, ("a header change assembled", r)

        base = sizes(out)[".text.m1"]
        write(gen, n=1, extra=3)
        r = A.assemble(gen, out, [], cache=cache)
        assembled = [n for n, v in r.items() if v != "cached"]
        assert assembled == [f"{mods[1]}.s"], ("a changed module not assembled alone", r)
        assert sizes(out)[".text.m1"] == base + 6, "the object lacks the changed module"

        plain = sizes(out)[".text.m0"]
        r = A.assemble(gen, out, ["-DXWING_SYNC=1"], cache=cache)
        assert all(v != "cached" for v in r.values()), ("other flags cached", r)
        assert sizes(out)[".text.m0"] == plain + 2, "the flags did not reach vasm"

        for k in range(A.KEEP + 2):
            write(gen, extra=10 + k)
            A.assemble(gen, out, [], cache=cache)
        kept = len(list((cache / mods[1].removesuffix(".s")).glob("*.o")))
        assert kept <= A.KEEP, ("cache not pruned", kept)


def plants():
    real_key, real_link = A.key, A.link

    def no_text(unit, flags, vasm):
        return hashlib.sha256(f"{unit.name}\0{flags}\0{vasm}".encode()).hexdigest()

    def no_flags(unit, flags, vasm):
        return real_key(unit, [], vasm)

    def unordered(ld, objs, out):
        part = out.with_suffix(".part")
        subprocess.run([ld, "-r", "-o", str(part), *map(str, objs)], check=True)
        part.replace(out)

    yield "a key ignoring the unit's text", "key", no_text
    yield "a key ignoring the flags", "key", no_flags
    yield "a link without the section order", "link", unordered
    A.key, A.link = real_key, real_link


def main() -> int:
    check()
    print("assemble_gen: order, cache and flag checks pass", flush=True)
    if "--sabotage" not in sys.argv:
        return 0
    caught = 0
    for label, name, fn in plants():
        saved = getattr(A, name)
        setattr(A, name, fn)
        try:
            check()
        except AssertionError as e:
            caught += 1
            print(f"plant caught: {label}: {e}")
        else:
            print(f"plant ESCAPED: {label}")
        finally:
            setattr(A, name, saved)
    print(f"{caught} of 3 plants caught")
    return 0 if caught == 3 else 1


if __name__ == "__main__":
    sys.exit(main())
