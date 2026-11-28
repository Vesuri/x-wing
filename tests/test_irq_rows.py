#!/usr/bin/env python3
"""The I2 proof's compute-row check with a row's excluded classes (translator/irq.py
check_rows, annotations/hle.csv `excludes`; owner decision 2026-11-27, docs/design.md).

On the proof gen runs (irq.Proof of the program with loop heads only):
- every production row passes;
- the sprite decoder row's plain-line copy (FRONTEND.OVL +17561, +17565, sync by
  annotations/irq-sync.csv) passes through its excludes, G, alone: each of its sync
  spans is of class G, the driver's DS, whose segment the native reads from the word
  at DRV_DS_SLOT (build/gen/equates.i, irq.GAME_DS_SLOT) to keep the destination's
  window apart from it; the recorded entries (tests/test_sprite_decode.py) hold the
  proof's paragraph for G there.

--sabotage: plants, each refused by check_rows (the row's sync access reported):
- the row's excludes dropped;
- a sync span of another class added to the copy (one the native does not exclude).
"""
from __future__ import annotations

import sys
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from translator import cfg, emit, image, irq  # noqa: E402
from translator.lower import DRVSEG  # noqa: E402

ROW = ("FRONTEND.OVL", 0x174DA)
COPIES = (("FRONTEND.OVL", 0x17561), ("FRONTEND.OVL", 0x17565))
MESSAGE = "compute row FRONTEND.OVL+174DA contains sync access"
SLOT = (DRVSEG + irq.GAME_DS_SLOT[1]) * 16 + irq.GAME_DS_SLOT[2]
ENTRIES = ROOT / "ref/dosbox/runs/native-sprite-m02i-intro-played/trace"


def rerun(proof, rows=None) -> list[str]:
    """check_rows alone (hle.csv's rows, or `rows`), its errors."""
    kept, kept_excluded = proof.errors, proof.row_excluded
    proof.errors, proof.row_excluded = [], set()
    real = image.rows
    try:
        with mock.patch.object(image, "rows", lambda name: rows if rows is not None and
                               name == "hle.csv" else real(name)):
            proof.check_rows()
        return [e for e in proof.errors if e.startswith(("compute row", "hle.csv"))]
    finally:
        proof.errors, proof.row_excluded = kept, kept_excluded


def main() -> int:
    prog = emit.Program(cfg.build(), sync={})
    assert ROW in prog.compute_rows, "the sprite decoder's row (annotations/hle.csv)"
    proof = irq.Proof(prog)
    assert not [e for e in proof.errors if e.startswith(("compute row", "hle.csv"))], proof.errors
    for k in range(4):
        ram = (ENTRIES / f"snap-entry{k}" / "ram.bin").read_bytes()
        held = ram[SLOT] | ram[SLOT + 1] << 8
        assert held == proof.paras["G"], f"entry {k}: G {proof.paras['G']:04X}, the slot holds {held:04X}"
    for n in COPIES:
        classes = {s[1] for s in proof.sync if s[0] == n}
        assert classes == {"G"}, f"{n}: sync spans of classes {classes}"
        assert n in proof.row_excluded, f"{n}: not admitted by the row's excludes"
    print(f"irq rows: {len(proof.compute_rows)} rows pass; the sprite decoder's copy admitted "
          f"by excludes G ({len(proof.row_excluded)} sync accesses)", flush=True)
    if "--sabotage" in sys.argv:
        rows = [dict(r, excludes="") if r["service"] == "sprite_decode" else r
                for r in image.rows("hle.csv")]
        got = rerun(proof, rows)
        assert any(e.startswith(MESSAGE) for e in got), ("plant excludes dropped escaped", got)
        print("plant excludes dropped caught:", got[0], flush=True)
        extra = (COPIES[0], "A0000", 0x0900, 0x0901, "w", True)
        proof.sync.add(extra)
        try:
            got = rerun(proof)
        finally:
            proof.sync.discard(extra)
        assert any(e.startswith(MESSAGE) for e in got), ("plant another class escaped", got)
        print("plant a span of another class caught:", got[0], flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
