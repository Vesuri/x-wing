#!/usr/bin/env python3
"""tests/host_run.py poll_problems: a reference recorded with another poll set
stands only where its run executed no point that differs.

Synthetic: the same set; a point removed, added or of another kind that the run
never executed (stands) or executed (a problem); a set not archived; a module
without its executed map. Recorded (where the references are local): every
host reference's set against make gen's: the intro's (m02i), which ran the
compute rows' loop heads, reported, and the entry's (m00), which loaded no
overlay, standing; or, recorded under the current set, accepted.
--sabotage: the executed map ignored, which the cases must catch.
"""
from __future__ import annotations

import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
import host_run as H  # noqa: E402

HEAD = b"module,offset,kind\n"


def polls(*rows) -> bytes:
    return HEAD + b"".join(f"{m},0x{o:05x},{k}\n".encode() for m, o, k in rows)


def case(tmp: Path, old: bytes, cur: bytes, ran: dict, archive: bool = True) -> list[str]:
    trace = tmp / "trace"
    sets = tmp / "sets"
    for d in (trace, sets):
        d.mkdir(exist_ok=True)
        for f in d.iterdir():
            f.unlink()
    for m, offs in ran.items():
        b = bytearray(0x100)
        for o in offs:
            b[o] = 1
        (trace / f"executed-{m}.bin").write_bytes(bytes(b))
    if archive:
        (sets / f"{H.fnv(old):016x}.csv").write_bytes(old)
    return H.poll_problems({"polls": f"{H.fnv(old):x}"}, trace, cur, sets)


def service_return_irqs():
    module = "XWING.EXE"
    rows = [
        ("svc", "0x04375", ""),
        ("seek", "0x04377", ""),
        ("irq", "0x04377", "08 svc=1 hits=0"),
        ("irq", "0x04377", "08 svc=1 hits=0"),
        ("svc_ret", "0x04377", ""),
        ("irq", "0x04377", "08 svc=2 hits=1"),
        ("svc", "0x04375", ""),
        ("irq", "0x04379", "08 svc=3 hits=0"),
        ("svc_ret", "0x04377", ""),
    ]
    records = [dict(kind=kind, module=module, offset=offset, detail=detail)
               for kind, offset, detail in rows]
    with patch.object(H, "trace_rows", return_value=iter(records)):
        irqs, releases = H.reference_inputs(None)
    resume = H.emit.label(module, 0x4377)
    next_instruction = H.emit.label(module, 0x4379)
    assert irqs == [(2, resume, 0, 8), (2, resume, 0, 8), (2, resume, 1, 8),
                    (3, next_instruction, 0, 8)] and not releases, irqs
    print("poll sets: exact service-return IRQ order")


def main() -> int:
    service_return_irqs()
    sabotage = "--sabotage" in sys.argv
    if sabotage:     # the plant: the executed map ignored
        real = H.poll_problems

        def planted(summary, trace, current=None, sets=H.POLL_SETS):
            empty = Path(tempfile.mkdtemp()) / "trace"
            empty.mkdir()
            for f in Path(trace).glob("executed-*.bin"):
                (empty / f.name).write_bytes(bytes(len(f.read_bytes())))
            return real(summary, empty, current, sets)
        H.poll_problems = planted
    base = [("M", 0x10, "loop"), ("M", 0x20, "access"), ("N", 0x30, "int")]
    cases = [
        ("same set", base, base, {"M": [0x10, 0x20]}, True, False),
        ("removed, not run", base, base[1:], {"M": [0x20], "N": [0x30]}, True, False),
        ("removed, run", base, base[1:], {"M": [0x10, 0x20]}, True, True),
        ("added, not run", base, base + [("M", 0x40, "loop")], {"M": [0x10]}, True, False),
        ("added, run", base, base + [("M", 0x40, "loop")], {"M": [0x40]}, True, True),
        ("kind changed, run", base, [("M", 0x10, "if")] + base[1:], {"M": [0x10]}, True, True),
        ("set not archived", base, base[1:], {"M": []}, False, True),
        ("no executed map", base, base[:2], {"M": [0x10]}, True, True),
    ]
    bad = []
    with tempfile.TemporaryDirectory() as t:
        tmp = Path(t)
        for name, old, cur, ran, archive, want in cases:
            got = case(tmp, polls(*old), polls(*cur), ran, archive)
            if bool(got) != want:
                bad.append(f"{name}: {'problems ' + str(got) if got else 'no problem'}")
    # recorded references
    current = H.POLLS.read_bytes()
    seen = 0
    for milestone, want in (("m02i-intro-played", True), ("m00-entry", False)):
        try:
            trace = H.host_reference(milestone)
        except (SystemExit, FileNotFoundError):
            continue
        summary = dict(kv.split("=", 1) for kv in (trace / "summary.txt").read_text().split())
        if int(summary.get("polls", "0"), 16) == H.fnv(current):
            want = False         # recorded under the current set
        got = H.poll_problems(summary, trace)
        seen += 1
        if bool(got) != want:
            bad.append(f"{milestone} ({trace.parent.name}): "
                       f"{'problems ' + str(got[:2]) if got else 'no problem'}, want "
                       f"{'a problem' if want else 'none'}")
    print(f"poll sets: {len(cases)} synthetic cases, {seen} recorded references")
    if sabotage:
        if not bad:
            print("not caught: the executed map ignored")
            return 1
        print(f"caught: the executed map ignored ({len(bad)} cases)")
        return 0
    for b in bad:
        print(b)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
