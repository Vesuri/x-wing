"""translator/gen.py's IRQ0 proof cache (proved, proof_key, footprint_key): a stored
proof is taken only under the key of the inputs it was proved on, a stored handler
footprint only under the key of the handler's.

Checks, with a stand-in for irq.prove (the proof itself is not run here; gen-check's
byte-identical regeneration compares a cached generation with build/gen):
- the key changes with each module's input digest (translator sources, annotations,
  the module files: gen.inputs_digest, the G1 header's) and with the lowering's plant
  switch;
- the first proof is stored, the same key gives its outputs back without proving,
  another key proves again and leaves one entry;
- the handler's key changes with the program's graph and with the annotations it reads
  (irq-hooks.csv, irq-bounds.csv, entries.csv), not with hle.csv; the HLE hooks are
  added to a copy of the footprint, and its data gives it back;
- another proof key with the same handler key proves with the stored footprint,
  another handler key without it, each leaving one entry;
- a failing proof stores nothing, its footprint neither.
`--sabotage`: a key without the plant switch, without one module's digest, a cache
that ignores the key, a handler key without the graph or without irq-hooks.csv, and
HLE hooks added to the kept footprint must each be caught.
"""

from __future__ import annotations

import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from translator import gen, image, irq, lower  # noqa: E402


class Stub:
    def __init__(self, tag, footprint=None):
        self.tag = tag
        self.handler_fp = footprint or irq.Footprint(nodes={("FLIGHT.OVL", 0x30fe5)}, depth=len(tag))

    def sync_points(self):
        return {("FLIGHT.OVL", 0x30fe5): "loop", ("XWING.EXE", 0x2670): f"access-{self.tag}"}

    def rows(self):
        return [f"mem,G,0x0000,0x0001,r,{self.tag}"]

    def summary(self):
        return f"irq footprint: stub {self.tag}"


def footprint_keys() -> None:
    """The handler's key: its inputs but hle.csv, and the program's graph."""
    real_files, real_graph = gen.digest_bytes, gen.graph_digest
    gen.graph_digest = lambda prog: "graph"
    try:
        base = gen.footprint_key(None)
        gen.graph_digest = lambda prog: "other graph"
        assert gen.footprint_key(None) != base, "the handler's key ignores the graph"
        gen.graph_digest = lambda prog: "graph"
        for name in ("irq-hooks.csv", "irq-bounds.csv", "entries.csv", "hle.csv"):
            gen.digest_bytes = lambda f, name=name: real_files(f) + (b"x" if f.name == name else b"")
            try:
                same = gen.footprint_key(None) == base
            finally:
                gen.digest_bytes = real_files
            if name == "hle.csv":
                assert same, "the handler's key takes hle.csv"
            else:
                assert not same, ("the handler's key ignores", name)
    finally:
        gen.digest_bytes, gen.graph_digest = real_files, real_graph
    # the HLE hooks: added at the footprint's nodes, the kept footprint left as it was
    fp = irq.Footprint(nodes={("FLIGHT.OVL", 0x30fe5), ("FLIGHT.OVL", 0x31000)})
    out = irq.with_hooks(fp, {("FLIGHT.OVL", 0x30fe5): (("FLIGHT.OVL", 0x3101b), "rt_hle_x"),
                              ("FLIGHT.OVL", 0x40000): (("FLIGHT.OVL", 0x40001), "rt_hle_y")})
    assert dict(out.hooks) == {"rt_hle_x": {"FLIGHT.OVL+30FE5"}}, ("hooks", dict(out.hooks))
    assert not fp.hooks, "the kept footprint took this program's hooks"
    again = irq.footprint_of(irq.footprint_data(out))
    assert again == out, "the footprint's data does not give it back"


def check() -> None:
    footprint_keys()
    base = gen.proof_key()
    real = gen.inputs_digest
    for m in (*image.SCOPE, gen.PROGRAM):
        gen.inputs_digest = lambda mod, m=m: real(mod) + ("x" if mod == m else "")
        try:
            assert gen.proof_key() != base, ("the key ignores", m)
        finally:
            gen.inputs_digest = real
    lower.VRAM_PLANT = not lower.VRAM_PLANT
    try:
        assert gen.proof_key() != base, "the key ignores the plant switch"
    finally:
        lower.VRAM_PLANT = not lower.VRAM_PLANT

    calls = []
    real_prove, real_program = gen.irq.prove, gen.emit.Program
    real_key, real_fkey = gen.proof_key, gen.footprint_key
    gen.emit.Program = lambda units, sync: None
    key, fkey = ["k1"], ["f1"]
    gen.proof_key = lambda: key[0]
    gen.footprint_key = lambda prog: fkey[0]
    try:
        with tempfile.TemporaryDirectory(prefix="proof-cache-") as d:
            cache = Path(d)

            def prove(_, footprint=None):
                calls.append((key[0], footprint))
                return Stub(key[0], footprint)
            gen.irq.prove = prove
            first = gen.proved(None, cache)
            again = gen.proved(None, cache)
            assert [c for c, _ in calls] == ["k1"], ("the same key proved again", calls)
            assert calls[0][1] is None, "a first proof given a footprint"
            assert isinstance(again, gen.CachedProof), "the stored proof not taken"
            assert again.sync_points() == first.sync_points(), "sync points differ"
            assert list(again.sync_points()) == list(first.sync_points()), "sync order differs"
            assert again.rows() == first.rows(), "footprint rows differ"
            # another proof key, the handler's inputs the same: its footprint is taken
            key[0] = "k2"
            other = gen.proved(None, cache)
            assert [c for c, _ in calls] == ["k1", "k2"] and not isinstance(other, gen.CachedProof), \
                "another key took the stored proof"
            assert calls[1][1] == first.handler_fp, "the stored handler footprint not taken"
            assert [f.name for f in cache.glob("*.json")] == ["k2.json"], "old entries kept"
            # another handler key: proved in full, one footprint kept
            key[0], fkey[0] = "k3", "f2"
            gen.proved(None, cache)
            assert calls[2][1] is None, "another handler key took the stored footprint"
            assert [f.name for f in (cache / "handler").iterdir()] == ["f2.pkl"], "old footprints kept"

            def fail(_, footprint=None):
                raise RuntimeError("violation")
            gen.irq.prove = fail
            key[0], fkey[0] = "k4", "f3"
            try:
                gen.proved(None, cache)
            except RuntimeError:
                pass
            else:
                raise AssertionError("a failing proof passed")
            assert [f.name for f in cache.glob("*.json")] == ["k3.json"], "a failing proof stored"
            assert [f.name for f in (cache / "handler").iterdir()] == ["f2.pkl"], \
                "a failing proof's footprint stored"
    finally:
        gen.irq.prove, gen.emit.Program = real_prove, real_program
        gen.proof_key, gen.footprint_key = real_key, real_fkey


def plants():
    import hashlib
    real_key, real_proved = gen.proof_key, gen.proved

    def no_switch():
        h = hashlib.sha256()
        for m in (*image.SCOPE, gen.PROGRAM):
            h.update(gen.inputs_digest(m).encode())
        return h.hexdigest()

    def no_module():
        h = hashlib.sha256(f"vram plant {lower.VRAM_PLANT}\0".encode())
        for m in (*image.SCOPE[:-1], gen.PROGRAM):
            h.update(gen.inputs_digest(m).encode())
        return h.hexdigest()

    def any_entry(units, cache=gen.PROOF_CACHE):
        import json
        old = sorted(cache.glob("*.json")) if cache and cache.exists() else []
        if old:
            return gen.CachedProof(json.loads(old[0].read_text()))
        return real_proved(units, cache)

    real_fkey, real_hooks = gen.footprint_key, irq.with_hooks

    def no_graph(prog):
        saved = gen.graph_digest
        gen.graph_digest = lambda _: "fixed"
        try:
            return real_fkey(prog)
        finally:
            gen.graph_digest = saved

    def into_kept(fp, hle):
        for n in fp.nodes:
            if n in hle:
                fp.hooks[hle[n][1]].add(irq.site(n))
        return fp

    yield "the key without the plant switch", gen, "proof_key", no_switch
    yield "the key without the driver's digest", gen, "proof_key", no_module
    yield "a cache ignoring the key", gen, "proved", any_entry
    yield "the handler's key without the graph", gen, "footprint_key", no_graph
    yield "the handler's key without irq-hooks.csv", gen, "HANDLER_SKIPS", {"hle.csv", "irq-hooks.csv"}
    yield "the HLE hooks added to the kept footprint", irq, "with_hooks", into_kept
    gen.proof_key, gen.proved, gen.footprint_key, irq.with_hooks = real_key, real_proved, real_fkey, real_hooks


def main() -> int:
    check()
    print("proof cache: key and store checks pass", flush=True)
    if "--sabotage" not in sys.argv:
        return 0
    caught = 0
    for label, mod, name, fn in plants():
        saved = getattr(mod, name)
        setattr(mod, name, fn)
        try:
            check()
        except AssertionError as e:
            caught += 1
            print(f"plant caught: {label}: {e}")
        else:
            print(f"plant ESCAPED: {label}")
        finally:
            setattr(mod, name, saved)
    print(f"{caught} of 6 plants caught")
    return 0 if caught == 6 else 1


if __name__ == "__main__":
    sys.exit(main())
