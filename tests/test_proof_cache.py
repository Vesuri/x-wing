"""translator/gen.py's IRQ0 proof cache (proved, proof_key): a stored proof is taken
only under the key of the inputs it was proved on.

Checks, with a stand-in for irq.prove (the proof itself is not run here; gen-check's
byte-identical regeneration compares a cached generation with build/gen):
- the key changes with each module's input digest (translator sources, annotations,
  the module files: gen.inputs_digest, the G1 header's) and with the lowering's plant
  switch;
- the first proof is stored, the same key gives its outputs back without proving,
  another key proves again and leaves one entry;
- a failing proof stores nothing.
`--sabotage`: a key without the plant switch, without one module's digest, and a cache
that ignores the key must each be caught.
"""

from __future__ import annotations

import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from translator import gen, image, lower  # noqa: E402


class Stub:
    def __init__(self, tag):
        self.tag = tag

    def sync_points(self):
        return {("FLIGHT.OVL", 0x30fe5): "loop", ("XWING.EXE", 0x2670): f"access-{self.tag}"}

    def rows(self):
        return [f"mem,G,0x0000,0x0001,r,{self.tag}"]

    def summary(self):
        return f"irq footprint: stub {self.tag}"


def check() -> None:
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
    real_prove, real_program, real_key = gen.irq.prove, gen.emit.Program, gen.proof_key
    gen.emit.Program = lambda units, sync: None
    key = ["k1"]
    gen.proof_key = lambda: key[0]
    try:
        with tempfile.TemporaryDirectory(prefix="proof-cache-") as d:
            cache = Path(d)

            def prove(_):
                calls.append(key[0])
                return Stub(key[0])
            gen.irq.prove = prove
            first = gen.proved(None, cache)
            again = gen.proved(None, cache)
            assert calls == ["k1"], ("the same key proved again", calls)
            assert isinstance(again, gen.CachedProof), "the stored proof not taken"
            assert again.sync_points() == first.sync_points(), "sync points differ"
            assert list(again.sync_points()) == list(first.sync_points()), "sync order differs"
            assert again.rows() == first.rows(), "footprint rows differ"
            key[0] = "k2"
            other = gen.proved(None, cache)
            assert calls == ["k1", "k2"] and not isinstance(other, gen.CachedProof), \
                "another key took the stored proof"
            assert [f.name for f in cache.iterdir()] == ["k2.json"], "old entries kept"

            def fail(_):
                raise RuntimeError("violation")
            gen.irq.prove = fail
            key[0] = "k3"
            try:
                gen.proved(None, cache)
            except RuntimeError:
                pass
            else:
                raise AssertionError("a failing proof passed")
            assert [f.name for f in cache.iterdir()] == ["k2.json"], "a failing proof stored"
    finally:
        gen.irq.prove, gen.emit.Program, gen.proof_key = real_prove, real_program, real_key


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

    yield "the key without the plant switch", "proof_key", no_switch
    yield "the key without the driver's digest", "proof_key", no_module
    yield "a cache ignoring the key", "proved", any_entry
    gen.proof_key, gen.proved = real_key, real_proved


def main() -> int:
    check()
    print("proof cache: key and store checks pass", flush=True)
    if "--sabotage" not in sys.argv:
        return 0
    caught = 0
    for label, name, fn in plants():
        saved = getattr(gen, name)
        setattr(gen, name, fn)
        try:
            check()
        except AssertionError as e:
            caught += 1
            print(f"plant caught: {label}: {e}")
        else:
            print(f"plant ESCAPED: {label}")
        finally:
            setattr(gen, name, saved)
    print(f"{caught} of 3 plants caught")
    return 0 if caught == 3 else 1


if __name__ == "__main__":
    sys.exit(main())
