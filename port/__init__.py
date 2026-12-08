"""X-Wing's facts for the shared x86 translator (translator/port.py).

The tables are in annotations/ (modules.csv, irq-ports.csv and the older ones); the
image model is tools/xwing_model.py, with the names the translator's contract needs
added below. The translator is the second lineage (port.VARIANTS "lineage_b"): its
modules in translator/lineage_b/.

A build translates one music driver, DRIVER: the Sound Blaster setup's ADLIB_W.IMS by
default, or with XWING_DRIVER=ADLIB.IMS the AdLib setup's (port/driver.py).
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent

DRIVERS = ("ADLIB.IMS", "ADLIB_W.IMS")   # the drivers a build may translate
DRIVER = os.environ.get("XWING_DRIVER") or "ADLIB_W.IMS"
if DRIVER not in DRIVERS:
    raise SystemExit(f"XWING_DRIVER={DRIVER}: not one of {' '.join(DRIVERS)}")

sys.path.insert(0, str(REPO / "tools"))
import xwing_model as MODEL  # noqa: E402

# The contract's model names the model does not define itself.
# (lists, as the contract's: translator/check.py adds them to lists)
MODEL.SCOPE = [MODEL.ROOT, "FRONTEND.OVL", "FLIGHT.OVL", DRIVER]
MODEL.X86_SCOPE = MODEL.SCOPE
MODEL.OUT_OF_SCOPE = list(MODEL.OUT_OF_SCOPE)
MODEL.module_path = lambda name: MODEL.REF / name
MODEL.image_file = lambda: MODEL.REF / MODEL.ROOT

# The generator name in the G1 header.
VERSION = "xwing-gen 1 (ir, 68020)"

OPTIONS = {
    "cpu": "8086+186",      # the 80186 forms (docs/external-surface.md, translator fit)
    "overlays": "thunks",   # the game's own manager reached through thunks (docs/overlay-manager.md)
    "interrupts": "async",  # the footprint proof (docs/irq-plan.md)
    "drivers": True,        # the music driver at its measured segment (modules.csv)
    "ems": "es-guard",      # ES accesses guarded, DS guarded in listed code (annotations/ems-ds.csv)
}

# The ignored inputs `make gen` reads: the configured install (the model's REF) and the
# reference runs (its RUNS).
GEN_INPUTS = ("tmp/dos/configured-sb/XWING", "ref/dosbox/runs")

LOADSEG = 0x0822        # root load segment of every reference run (docs/dos-reference.md)

# The reference BIOS's INT 08h handler (F000:FEA5), the timer handler's chain.
BIOS_ENTRY = 0xFFEA5

VRAM_MODULES = ("FRONTEND.OVL", "FLIGHT.OVL")

# Divide error, print screen, timer, Ctrl-Break, critical error (docs/external-surface.md)
GUEST_VECTORS = frozenset({0x00, 0x05, 0x08, 0x23, 0x24})

SYNC_SYMBOL = "XWING_SYNC"

# The video DS fallback's plant (make t-vram-ds-plant)
VRAM_PLANT = os.environ.get("XWING_VRAM_PLANT") == "es"

# The transitional variants where this port's translator differs (translator/port.py
# VARIANT_DEFAULTS).
VARIANTS = {
    "lineage_b": ("cfg", "emit", "gen", "irq", "lower", "smc"),
    "lower_rep_short": True,
    "assembly_units": True,     # each generated file its own unit (tools/assemble_gen.py)
}

# Map outputs (tools/sweep.py), which hold rows of every driver: no carrying over
MAPPED = ("indirect.csv", "code-pointers.csv")


def annotation_rows(name: str, rows: list[dict]) -> list[dict]:
    """An annotation file's rows for this build: a row whose `driver` column names a
    driver applies to that driver's build only, and a row of a driver's code to that
    driver's build only (ADLIB.IMS rows carry, below); in a build of another driver than
    ADLIB.IMS, a hand-written row of ADLIB.IMS code applies to the same instruction of
    DRIVER unless the file has a DRIVER row at the same offset (port/driver.py carry)."""
    out = [r for r in rows if r.get("driver") in (None, "", DRIVER)]
    if name in MAPPED:      # targets in the driver the build does not translate are dropped
        other = tuple(f"{d}+" for d in DRIVERS if d != DRIVER)
        for r in out:
            for col in ("switch_targets", "traced_targets"):
                if r.get(col):
                    r[col] = " ".join(x for x in r[col].split() if not x.startswith(other))
        return out
    if out and "module" in out[0]:      # another driver's own rows never apply
        out = [r for r in out if r["module"] not in DRIVERS or r["module"] in (DRIVER, DRIVERS[0])]
    if DRIVER == DRIVERS[0] or not out or "module" not in out[0]:
        return out
    from . import driver
    # the row's key column and the code offsets it names (flags.csv: a PUSHF and its POPF);
    # a table with none names no code (modules.csv)
    pick = next(((k, c) for k, c in (("offset", ("offset",)), ("first", ("first", "last")),
                                      ("save", ("save", "restore")),
                                      ("site", ("site",))) if k in out[0]), None)
    if pick is None:
        return out
    key, cols = pick
    own = {r[key] for r in out if r["module"] == DRIVER}
    keep = []
    for r in out:
        if r["module"] == DRIVERS[0]:
            if r[key] in own:
                continue
            for col in cols:
                driver.carry(int(r[col], 16))
            r["module"] = DRIVER
        keep.append(r)
    return keep


def driver_layout() -> list[tuple[str, int]]:
    """The effect capture's driver layout (port/driver.py capture_layout)."""
    from . import driver
    return driver.capture_layout()


def irq_facts() -> dict:
    """The footprint proof's driver tables (port/irq.py)."""
    from . import irq
    return irq.facts()
