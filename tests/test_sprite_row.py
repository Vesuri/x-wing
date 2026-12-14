#!/usr/bin/env python3
"""FLIGHT's scaled sprite row (annotations/hle.csv service sprite_row, FLIGHT.OVL+2368E..
+2386A, src/runtime/compute_sprite_row.s) against the original x86.

Adapted from Secret Weapons of the Luftwaffe's tests/test_sprite_packet.py (commit
pinned in manifest/references.tsv; the same engine's sprite row): the original under
tools/compute_oracle.py from the entry to the row's tail +2386D, or to the walk loop
head +2376C or the clipped loop head +237CF where the native leaves (DF set, a drawn
span's start outside the cells: the generated dispatch), RET plants and restores in
the D16 cells admitted (compute_oracle.run cells=, native-compute "Code writes and the
cell walk"). The native runs linked against the generated program (its cell walk and
cache) under both EMS harness modes (compute_oracle.EMSHarness: the packet bytes in
the frame); compare over all RAM, registers, live flags, the code and VRAM write
addresses and the video marks' coverage; the native's writes into the cells a subset
of the original's and its cell cache (`_cov` through `_plant`) at the endpoint one the
walk reaches on the generated body's calls (`cached`; docs/design.md "A native's cell
runs from their bytes": a span over MOV cells is stored from their bytes). A declined case leaves
every register, flag and byte untouched (d7 = 0) and calls no runtime.

Cases: synthetic rows (the tail, clipped (each walk case also clipped: both bounds,
starts below 0, a bound below 0, the low bound above the high), both walk setups, CX and AX extremes, DI
stepping up and down, the DS window, CX and packet-wrap guards; the walk loop over
RET cells, MOV and reload cells, a row segment reaching the cells, meeting the screen
or in the EMS frame, DF set and span starts outside the cells; the packet bytes in
the EMS frame) and the entries recorded by tools/native_entries.py spriterow
FLIGHT.OVL+2368E 1,40,400,3000 --milestones m12-training-flight,m17-combat-film
(--entries; missing ones fail), each also with CX 0, 1 and 2D89h.

--generated: the declined generated body against the original first (S4), which
records the cell cache per case. --predecessors: the native entered through every
kind of predecessor. --sabotage: plants in the native's source, each caught.
"""
import argparse
from functools import lru_cache
from pathlib import Path
import random
import sys
import os
import re
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'tests')]
import m68k_blocks as B  # noqa: E402
from tools import compute_oracle as O  # noqa: E402
from translator import emit, image  # noqa: E402
from translator.ir import FLAGS, FLAG_BIT, STATUS  # noqa: E402
from translator.support import equates  # noqa: E402

MODULE = 'FLIGHT.OVL'
FIRST = (MODULE, 0x2368e)
OFF = 0x1b830                           # module offset - IP in CS
CS = B.LOADSEG + 0x200e
BASE = CS * 16 - OFF                    # FLIGHT.OVL's offset 0, linear
ENDPOINTS = (0x237cf, 0x2386d)          # resumes 1, 2
HEAD = 0x2376c                          # the walk loop head: resume 4 (root loop heads 236D2, 2376C)
CLIP = 0x237cf                          # the clipped loop head: resume 1
RESUME = {0x237cf: 1, 0x2386d: 2, HEAD: 4}
CELLS = (0x921f, 0xaa2a)                # the cell walk's IPs (D16), as the native checks DX
WALK = ('smc_walk', 'smc_walk_wb', 'smc_walk_plant', 'smc_walk_cov', 'smc_expose')
PREDECESSORS = ('direct', 'jump', 'call', 'taken', 'fall', 'indirect', 'return')
TAG = 'spriterow'
LIMIT = 4000000
PLANTS = {
    'store': ('move.w\t(sr_colours,pc,d1.w*2),-1(a0)', 'nop'),
    'carry': ('addx.w\td6,d2\n\tmove.w\td2,-3(a0)', 'add.w\td6,d2\n\tmove.w\td2,-3(a0)'),
    'code-window': ('cmp.l\t#$1000,d7\n\tblt\tsr_decline', 'nop'),
    'wrap': ('cmp.w\t#$2d89,d1\n\tbhi\tsr_decline', 'nop'),
    'step': ('cmp.w\t#-1,($7ffe-$4978,a3)\n\tbne\tsr_decline4', 'nop'),
    'packet-wrap': ('cmp.l\t#$10000,d6\n\tbhi\tsr_decline4', 'nop'),
    'guard': ('jsr\trt_ems_es\t\t; a1: the base for these bytes', 'nop'),
    'decline': ('sr_decline:\n\tmoveq\t#0,d7', 'sr_decline:\n\taddq.w\t#1,a4\n\tmoveq\t#0,d7'),
    'bounds': ('cmp.w\t($7ffe-$4ada,a3),d0\t; CMP AX,[4ADA]; JAE 23737 (else the clip)\n\tbcs',
               'cmp.w\t($7ffe-$4ada,a3),d0\t; CMP AX,[4ADA]; JAE 23737 (else the clip)\n\tbhi'),
    'push': ('move.w\t($7ffe-$b032,a0),-1(a2,d4.w)\n\tmove.w\t($7ffe-$b034,a0),d3\n.walk:',
             'move.w\t($7ffe-$b036,a0),-1(a2,d4.w)\n\tmove.w\t($7ffe-$b034,a0),d3\n.walk:'),
    # the packet loop leaves BX's register alone, so the pop's SP (not its reload) is the fault
    'pop': ('move.w\t-1(a2,d4.w),d3\t\t; POP BX\n\tsubq.w\t#2,d4', 'move.w\t-1(a2,d4.w),d3'),
    'resume': ('sr_clipped:\n\tmoveq\t#SR_CLIPPED,d7', 'sr_clipped:\n\tmoveq\t#SR_TAIL,d7'),
    'head': ('cmp.w\t#$180c,d7\n\tbcc\tsr_leave', 'cmp.w\t#$180d,d7\n\tbcc\tsr_leave'),
    'df': ('tst.b\tG_DF(a6)\n\tbne\tsr_resume', 'nop'),
    'dx': ('move.w\ta5,d2\t\t\t; MOV DX,DI', 'nop'),
    'plant': ('move.b\t#$c3,(a0)', 'nop'),
    'plant-tag': ('move.w\td6,smc_walk_plant\nsr_planted:', 'sr_planted:'),
    'restore': ('rol.w\t#8,d0\n\tmove.b\td0,(a0,d7.w)\n\trol.w\t#8,d0', 'move.b\td0,(a0,d7.w)'),
    'restore-tag': ('move.w\t#-1,smc_walk_plant\nsr_prest:', 'sr_prest:'),
    'bp': ('move.w\t(sp),d5\t\t\t; MOV BP,DS', 'nop'),
    'push-ds': ('move.w\tG_DS(a6),-1(a2,d4.w)', 'move.w\t2(sp),-1(a2,d4.w)'),
    'ds-base': ('movea.l\t4(sp),a3', 'nop'),
    'expose': ('jsr\tsmc_expose\n\tbra\tsr_ds', 'bra\tsr_ds'),
    'vram': ('jsr\trt_vram_ds\t\t; a window meeting the screen', 'nop'),
    'ems-seg': ('.ems:\tjsr\trt_ems_seg', '.ems:\tnop'),
    'skip-push': ('move.w\t($7ffe-$b036,a0),-1(a2,d4.w)\n\tmove.w\t($7ffe-$b038,a0),d3\n.index:',
                  'move.w\t($7ffe-$b032,a0),-1(a2,d4.w)\n\tmove.w\t($7ffe-$b038,a0),d3\n.index:'),
    'skip-near': ('bne\t.index\n\tcmp.w\t($7ffe-$570a,a3),d6', 'beq\t.index\n\tcmp.w\t($7ffe-$570a,a3),d6'),
    'fraction': ('move.w\td5,($7ffe-$4987,a3)', 'nop'),
    'count': ('clr.w\t($7ffe-$499a,a3)', 'nop'),
    'bp-last': ("move.w\td1,d5\t\t\t; BP: the last packet's", 'nop'),
    'di-last': ('sub.w\td6,d7\n\tmovea.w\td7,a5\n\tmove.w\t-1(a2,d4.w),d3',
                'sub.w\td6,d7\n\tmove.w\t-1(a2,d4.w),d3'),
    'overlap': ('bcs\tsr_decline4\n\tbra.s\t.apart', 'nop\n\tbra.s\t.apart'),
    'overlap-below': ('cmp.l\td6,d7\n\tbhi\tsr_decline4', 'nop'),
    'direct-low': ('sr_segment:\n\tcmp.w\t#$32d4,d7\n\tbcs\tsr_plant\n', 'sr_segment:\n'),
    'direct-high': ('cmp.w\t#$9001,d7\n\tbcc\tsr_plant\n\tmove.w\td7,24(sp)', 'move.w\td7,24(sp)'),
    'direct-whole': ('and.w\td6,d5\n\tbeq\tsr_cells', 'bra\tsr_cells'),
    'direct-whole-clip': ('and.w\td6,d5\n\tbne\tsr_plant\ncl_cells:', 'and.w\td6,d5\ncl_cells:'),
    # the last segment found in the window (24(sp)): each loop's compare
    'segment-walk': ("cmp.w\t24(sp),d7\t\t; the walk loop's: the last found in the window\n\tbne\tsr_segment", 'nop'),
    'segment-clip': ("cmp.w\t24(sp),d7\t\t; the clipped loop's: the last found in the window\n\tbne\tsr_segment", 'nop'),
    'direct-form': ('cmp.w\t#$8788,d5\n\tbne\tsr_back', 'nop'),
    'direct-index': ('neg.w\td5\n\tmove.b\td0,(a3,d5.w)', 'neg.l\td5\n\tmove.b\td0,(a3,d5.l)'),
    'direct-push': ('swap\td7\t\t\t; PUSH DS\n\tmove.w\td7,-1(a2,d4.w)', 'swap\td7'),
    'direct-ds': ('movea.l\t(4,sp),a3\t\t; MOV DS,BP\n\tmove.w\t(sp),d5', 'move.w\t(sp),d5'),
    'direct-bp': ('move.w\t(sp),d5\n\tbra\t\\3', 'bra\t\\3'),
    'direct-back': ('swap\td7\n\tmove.w\td7,-1(a2,d4.w)\n\tmovea.l\t(4,sp),a3\n\tbra\tsr_plant',
                    'swap\td7\n\tmovea.l\t(4,sp),a3\n\tbra\tsr_plant'),
    'clip-df': ('tst.b\tG_DF(a6)\n\tbne\tsr_clipped', 'nop'),
    'clip-count': ('cmp.w\t#63,d1\t\t\t; the span list', 'cmp.w\t#64,d1\t\t\t; the span list'),
    'clip-ret-frame': ('move.l\t#RET_IPC<<16|1,-(sp)', 'move.l\t#RET_IP<<16|1,-(sp)'),
    'clip-colour': ('cmp.b\t-4(a4),d6\t\t; MOV AX,[SI+2]; CMP AH,[497C]; JE\n\tbeq.s\tcl_next', 'cmp.b\t-4(a4),d6'),
    'clip-start': ('bge.s\t.in\n\tmove.w\ta0,d7\n.in:', 'bge.s\t.in\n.in:'),
    'clip-right': ('.in:\tcmp.w\t($7ffe-$4adc,a3),d7\n\tbgt.s\tcl_next', '.in:\tcmp.w\t($7ffe-$4adc,a3),d7'),
    'clip-end-neg': ('bmi.s\tcl_eskip', 'nop'),
    'clip-end-left': ('cmp.w\ta0,d7\n\tbge\tcl_draw', 'bra\tcl_draw'),
    'clip-pushed': ('movea.l\ta4,a5\t\t\t; the segment pushed', 'nop\t; '),
    'clip-ax': ('move.w\t(a4),d0\t\t\t; AX: the last span', 'nop\t; '),
    'clip-settle-start': ('move.w\t-2(a5),d7\t\t; its start, clamped\n\tbmi.s\t.left', 'move.w\t-2(a5),d7'),
    'clip-settle-far': ('.near:\tmove.w\t($7ffe-$b032,a0),d6', '.near:\tmove.w\t($7ffe-$b036,a0),d6'),
    'clip-word': ('move.w\td6,-1(a2,d4.w)\n\tsubq.w\t#2,d4', 'subq.w\t#2,d4'),
    'clip-ax-seg': ('bne.s\t.dx\n\tmove.w\td6,d0', 'bne.s\t.dx'),
    'clip-dx': ('move.w\t-1(a3,d6.w),d2\n\tadd.w\t($7ffe-$49ba,a3),d2\n.out:', 'move.w\t-1(a3,d6.w),d2\n.out:'),
    'clip-leave': ('cmp.w\t#$aa2b,d6\n\tbcc\tcl_settle', 'nop'),
    'clip-leave-ret': ('cmp.w\t#CP_END,d7\n\tbcc\tcl_settle', 'nop'),
    'clip-draw-start': ('bge.s\t.in\n.left:\tmove.w\ta0,d6', 'bge.s\t.in\n.left:'),
    'clip-left-reg': ('movea.w\t($7ffe-$4ada,a3),a0\ncl_loop:', 'movea.w\t($7ffe-$4adc,a3),a0\ncl_loop:'),
    'clip-draw-neg': ('move.w\t-2(a4),d6\t\t; MOV DI,[SI]: clamped\n\tbmi.s\t.left', 'move.w\t-2(a4),d6'),
    'clip-end-clamp': ('move.w\t($7ffe-$4adc,a3),d7\n\taddq.w\t#1,d7', 'move.w\t($7ffe-$4adc,a3),d7'),
    'clip-draw-far': ('.near:\taddq.w\t#2,d4\t\t\t; PUSH CS:[B032]; MOV BX,CS:[B034]\n\tmove.w\t($7ffe-$b032,a0),-1(a2,d4.w)\n\tmove.w\t($7ffe-$b034,a0),d3\n.di:',
                      '.near:\taddq.w\t#2,d4\n\tmove.w\t($7ffe-$b036,a0),-1(a2,d4.w)\n\tmove.w\t($7ffe-$b034,a0),d3\n.di:'),
    'clip-cellsel': ('tst.b\t15(sp)\t\t\t; the clipped loop\'s (its return, no PUSH DS)\n\tbne\tcl_whole', 'nop'),
    'clip-cells-ret': ('CELLRUN\tRET_IPC,0,cl_drawn', 'CELLRUN\tRET_IP,0,cl_drawn'),
    'clip-cells-push': ('CELLRUN\tRET_IPC,0,cl_drawn', 'CELLRUN\tRET_IPC,1,cl_drawn'),
    'clip-nopush': ('tst.b\t15(sp)\t\t\t; the clipped loop: no PUSH DS\n\tbne.s\t.nopush', 'nop'),
    'clip-mode': ('sr_prest:\n\ttst.b\t15(sp)\n\tbne\tcl_drawn', 'sr_prest:'),
    'clip-last-draw': ('move.l\ta4,16(sp)', 'nop'),
    'clip-di-draw': ('move.w\ta5,22(sp)\t\t; DI: the RET', 'nop\t; '),
    'clip-di-skip': ('cmp.b\t(a0),d6\n\tbne.s\t.span', 'bra.s\t.span'),
    'clip-di-right': ('.ds:\tcmp.w\t($7ffe-$4adc,a3),d7\n\tbgt.s\t.di', '.ds:'),
    'clip-cells-pop': ('subq.w\t#2,d4\t\t\t; the RET\'s pop (no PUSH DS)', 'nop'),
    'clip-di-out': ('movea.w\t20(sp),a5\t\t; DI', 'nop\t; '),
    'tail-pop': ('move.w\t-1(a2,d4.w),d0\t\t; POP AX; JMP 803D', 'move.w\t-3(a2,d4.w),d0\t\t; POP AX; JMP 803D'),
}


class SpriteMismatch(AssertionError):
    def __init__(self, cases, detail):
        super().__init__(detail)
        self.cases = cases


def predecessor_cases():
    program.cache_clear()
    count = 0
    try:
        for predecessor in PREDECESSORS:
            count += run(predecessor=predecessor)
    except SpriteMismatch as error:
        return count + error.cases, [str(error)]
    return count, []


def reporting_controls():
    module = sys.modules[__name__]
    with patch.object(module, 'run', return_value=1):
        assert predecessor_cases() == (7, [])
    with patch.object(module, 'run', side_effect=SpriteMismatch(3, 'wrong state')):
        assert predecessor_cases() == (3, ['wrong state'])
    for error in (AssertionError('harness assertion'), RuntimeError('harness failure')):
        with patch.object(module, 'run', side_effect=error):
            try:
                predecessor_cases()
            except type(error) as caught:
                assert caught is error
            else:
                raise AssertionError('harness failure reported as a caught mismatch')


def wordat(ram, at):
    return ram[at] | ram[at + 1] << 8


def admitted(regs, ram):
    cx, di = regs['cx'], regs['di']
    if not (regs['cs'] + 0x1000 <= regs['ds'] <= 0x9000 and cx <= 0x2d89):
        return False
    if cx == 0:
        return True
    step = wordat(ram, regs['ds'] * 16 + 0x4978)
    if not (step == 1 and di + cx <= 0x10000 or step == 0xffff and di + 1 >= cx):
        return False
    if regs['es'] >= 0xd001:        # the EMS frame: apart from DS's window
        return True
    first = regs['es'] * 16 + (di if step == 1 else di + 1 - cx)
    held = regs['ds'] * 16 + 0x4987     # [4987]..[499B], in the loop's registers
    return first + cx <= held or first >= held + 0x15


def word(ram, at, value):
    ram[at:at + 2] = (value & 0xffff).to_bytes(2, 'little')


def cells(ram, cs, rng, fill, low=None):
    """The cell walk's bytes (D16 forms): all RET (any span start returns at
    once), or MOV cells on a 4-byte grid with a RET past the last, optionally
    reload cells (BX, DS from CS:B038/B036) and, with `low`, one MOV whose store
    rewrites a later cell's operand (the walk's own SMC under a low DS)."""
    base = cs * 16
    if fill == 'ret':
        ram[base + CELLS[0]:base + CELLS[1] + 1] = b'\xc3' * (CELLS[1] + 1 - CELLS[0])
        # past the cells a NOP the cell walk cannot follow, then a RET: a span start
        # there runs only in the original (the generated dispatch)
        ram[base + CELLS[1] + 1:base + CELLS[1] + 3] = b'\x90\xc3'
        return [CELLS[0] + k for k in range(0, CELLS[1] - CELLS[0], 37)]
    starts, at, operand_at = [], CELLS[0], 0
    while at + 10 <= CELLS[1]:
        starts.append(at)
        if fill == 'reload' and rng.randrange(12) == 0:     # MOV BX,CS:[B038]; MOV DS,CS:[B036]
            ram[base + at:base + at + 10] = bytes.fromhex('2e8b1e38b02e8e1e36b0')
            at += 10
            continue
        # under a low DS the stores stay below the row's code (+2368E): only cell 5's
        # reaches the cells
        span = 0x8000 if low is None else BASE + 0x2368e - low * 16 - 0x2222
        operand = rng.randrange(span)
        if fill in ('run', 'run-wrap'):     # runs of consecutive destinations
            operand = (operand_at + 1) & 0xffff if starts[1:] and rng.randrange(24) else (
                0xddde - 12 + rng.randrange(8) if fill == 'run-wrap' else operand)
            operand_at = operand
        ram[base + at:base + at + 4] = b'\x88\x87' + operand.to_bytes(2, 'little')
        at += 4
    ram[base + at] = 0xc3
    if fill == 'chain':     # under `low` (BX 2222h) each cell's store rewrites the operand
        for k, a in enumerate(starts[:-3]):     # three cells on (a warm cache goes stale)
            word(ram, base + a + 2, (base + starts[k + 3] + 2 - low * 16 - 0x2222) & 0xffff)
        return starts
    if low is not None:     # cell 5's store (BX 2222h) lands on a later cell's operand
        target = next(a for a in starts if base + a >= low * 16)
        word(ram, base + starts[5] + 2, (base + target + 2 - low * 16 - 0x2222) & 0xffff)
    return starts


@lru_cache(maxsize=1)
def synthetic():
    return tuple(synthetic_cases())


ROW_DS = {'walk-low': 0x2800, 'walk-vram': 0xa000, 'walk-vram2': 0x91a0, 'walk-ems': 0xe000}


def synthetic_cases():
    """Every path: tail (CX = 0, [4ADC] negative), clipped, both walk setups; CX
    and AX extremes; DI up and down; the DS window, CX and packet-wrap guards;
    the walk loop over RET cells, MOV and reload cells, a row segment reaching the
    cells, meeting the screen or in the EMS frame, DF set and span starts outside
    the cells; packet bytes in the EMS frame."""
    rng = random.Random(447)
    raw = B.relocated(image.load()[MODULE])
    settings = []
    for kind in ('vga', 'vga-near', 'clip', 'random'):
        for cx in (1, 2, 17, 255):
            for ax in (0, 1, 0x8001):
                for direction in (1, 0xffff, 0x140):
                    settings.append((kind, cx, ax, direction, {}))
    settings += [('vga', cx, 3, 1, extra) for cx, extra in (
        (0, {}), (0x2d89, {}), (0x2d8a, {}), (0xffff, {}),
        (1, {'ds': CS + 0xfff}), (1, {'ds': CS + 0x1000}),
        (1, {'ds': 0x9000}), (1, {'ds': 0x9001}),
        (5, {'di': 0xfffc}), (5, {'di': 0xfffb}), (1, {'es': 0xe0e3}), (40, {'es': 0xe3f8}))]
    settings += [('vga', 5, 3, 0xffff, {'di': 3}), ('vga', 5, 3, 0xffff, {'di': 4})]
    settings += [('tail', 5, 3, 1, {}), ('vga', 64, 3, 1, {}), ('vga', 0x150, 3, 1, {}),
                 ('vga', 0x1c0, 9, 1, {}), ('vga', 3, 3, 1, {'sp': 0}), ('vga', 3, 3, 1, {'sp': 1})]
    for kind in ('walk', 'walk-near', 'walk-skip', 'walk-reload', 'walk-low', 'walk-outside',
                 'walk-df', 'walk-vram', 'walk-vram2', 'walk-ems', 'walk-frame', 'walk-switch',
                 'walk-run', 'walk-wrap'):
        for cx in (1, 2, 9, 40, 200):
            settings.append((kind, cx, 3, 1, {}))
    # the packet bytes meeting [4987]..[499B] (the loop's registers): declined, and
    # their neighbours on both sides (last: the cases before keep their draws)
    settings += [('vga', cx, 3, 1, extra) for cx, extra in (
        (0x17, {'es': 0x5000, 'di': 0x4980}), (5, {'es': 0x5000, 'di': 0x4982}),
        (5, {'es': 0x5000, 'di': 0x499b}), (5, {'es': 0x5000, 'di': 0x499c}),
        (5, {'es': 0x5001, 'di': 0x4977}))]
    # one span from a cell's start to inside a later cell (its operand's low byte):
    # the RET planted there is executed as an operand, the run goes on to the cells' end
    settings += [('walk-odd', 1, 3, 1, {}) for _ in range(4)]
    # clipped rows (+237CF), last (the cases before keep their draws): both bounds,
    # starts below 0, a bound below 0, the low bound above the high. At most 63
    # packets: the span list (4 bytes a packet from DS:49DAh) stays below the bounds
    # [4ADA] and [4ADC], which the clipped loop reads
    settings += [(kind, cx, 3, 1, {'_clip': variant})
                 for kind in ('walk', 'walk-near', 'walk-skip', 'walk-reload', 'walk-low',
                              'walk-outside', 'walk-df', 'walk-vram', 'walk-vram2', 'walk-ems',
                              'walk-frame', 'walk-switch', 'walk-run', 'walk-wrap')
                 for cx in (1, 2, 9, 40, 63) for variant in range(4)]
    settings += [('walk', 64, 3, 1, {'_clip': variant}) for variant in range(4)]   # left at once
    # a clipped span from a cell's start to inside a later cell: not whole cells (cl_whole)
    settings += [('walk-odd', 1, 3, 1, {'_clip': variant}) for variant in (0, 3) for _ in range(4)]
    for index, (kind, cx, ax, direction, extra) in enumerate(settings):
        extra = dict(extra)
        clip = extra.pop('_clip', None)
        ram = bytearray(B.X.RAM)
        ram[BASE:BASE + len(raw)] = raw
        regs = dict(ax=ax, bx=0xabcd, cx=cx, dx=0x1234,
                    si=0x5555, di=rng.randrange(0x8000), sp=0xec00, bp=0xf000,
                    cs=CS, ip=FIRST[1] - OFF,
                    ds=0x5000, ss=0x7000, es=0xe0e3 if kind == 'walk-frame' else 0x6000,
                    flags=0x7202 | (index & 1) * 0x400 * (not kind.startswith('walk'))
                    | 0x400 * (kind == 'walk-df'))
        regs.update(extra)
        for seg in (regs['ds'], regs['es']):
            if seg * 16 + 65536 <= len(ram):
                ram[seg * 16:seg * 16 + 65536] = rng.randbytes(65536)
        low = ROW_DS.get(kind)
        pairs = (0x8000, 0x2222, 0x8800, 0x4444)    # plain rows: clear of the code and windows
        if low:
            pairs = (low, 0x2222, low, 0x2222)
        if kind == 'walk-switch':   # near: a plain row warms the cache; a skipped far span
            low, pairs = 0x2800, (0x8000, 0x2222, 0x2800, 0x2222)  # switches to one reaching the cells
            if clip is not None:    # clipped spans run a start's cells again: plain rows,
                low, pairs = None, (0x8000, 0x2222, 0x8800, 0x4444)    # MOV cells (no chain)
        for k in range(4):      # the walk's DS and BX pairs (cs:B032..B039)
            word(ram, regs['cs'] * 16 + 0xb032 + 2 * k, pairs[k])
        walk = kind.startswith('walk')
        fill = {'walk-reload': 'reload', 'walk-outside': 'ret', 'walk-df': 'ret',
                'walk-switch': 'chain' if clip is None else 'mov', 'walk-run': 'run',
                'walk-wrap': 'run-wrap'}.get(kind, 'mov' if walk else 'ret')
        starts = cells(ram, regs['cs'], rng, fill, low if kind in ('walk-low', 'walk-switch') else None)
        ds = regs['ds'] * 16
        word(ram, ds + 0x4978, direction)
        if kind != 'random':
            word(ram, ds + 0x4adc, 0x7fff if kind != 'tail' else 0x8000)
            word(ram, ds + 0x4ada, 0)
            word(ram, ds + 0x4985, rng.randrange(0x100))
            for k in range(0x200):          # small span ends: DX stays in bounds
                ram[ds + 0x585e + k] = 0
            word(ram, ds + 0x5712, 1 if kind in ('vga-near', 'walk-near')
                 or kind == 'walk-skip' and cx in (2, 40) else 0)
            # walk: the near limit among the packet's span indices, so a skipped
            # span (+2379E) can switch the DS and BX pair the first span pushed
            word(ram, ds + 0x570a, 8 if kind == 'walk-switch' else
                 rng.randrange(0x20, 0xe0) if walk else rng.randrange(0x200))
            if kind == 'walk-switch':
                word(ram, ds + 0x4985, 0)
            if kind == 'clip':
                word(ram, ds + 0x4ada, 0x7000)
            if kind == 'walk-odd':      # the span from table entry 2j to 2j + 1
                word(ram, ds + 0x4985, rng.randrange(0x80) * 2)
                ram[ds + 0x575e:ds + 0x585e] = bytes(0x100)
                ram[regs['es'] * 16 + regs['di']] |= 1
        if walk:    # span ends grow by 0/1 per packet; DI from a table of cell starts
            for k in range(16):
                word(ram, ds + 0x585e + 2 * k, k & 1)
            word(ram, ds + 0x4af8, 0x3000)
            word(ram, ds + 0x49ba, 0)
            # AH (0..1Eh, even) equal to [497C]: the span is skipped (+2379E)
            ram[ds + 0x497c] = rng.randrange(0, 0x20, 2) if kind == 'walk-skip' \
                else 0 if kind == 'walk-switch' else rng.randrange(0x20, 0x100)
            if kind == 'walk-switch':   # every fifth packet transparent (colour 0)
                es = regs['es'] * 16
                for j in range(4, cx, 5):
                    ram[es + ((regs['di'] + j) & 0xffff)] &= 0x0f
            first = 0 if kind == 'walk-switch' else rng.randrange(max(1, len(starts) - 1000))
            for k in range(0x400):      # rising span ends (a few cells), a far one back
                start = starts[min(first + 3 * k + rng.randrange(3), len(starts) - 1)]
                if k % 61 == 30:
                    start = starts[rng.randrange(len(starts))]
                if kind == 'walk-outside' and k % 7 == 3:     # the first just past the cells
                    start = rng.choice((CELLS[0] - 1, CELLS[1] + 1, 0x8000)) if k > 3 else CELLS[1] + 1
                if kind == 'walk-odd' and k & 1:
                    start += 2
                word(ram, ds + 0x3000 + 2 * k, start)
        if clip is not None:    # the span ends cross the bounds (ends grow 0/1 a packet)
            growth = cx // 2 + 1
            if clip in (0, 3):
                left = wordat(ram, ds + 0x4985) + rng.randrange(-2, growth // 2 + 2)
            else:
                word(ram, ds + 0x4985, -rng.randrange(1, growth + 2))
                left = 0 if clip == 1 else -rng.randrange(1, 6)
            word(ram, ds + 0x4ada, left)
            # a start clamped to a bound below 0: its cell, one each, at or before entry
            # 0's (a start below 0 left unclamped reads another); own draws: the cases
            # after keep theirs
            own, zero = random.Random(index), wordat(ram, ds + 0x3000)
            near = [c for c in starts if zero - 0x40 <= c <= zero] or [zero]
            for k in range(1, 8):
                word(ram, ds + 0x3000 - 2 * k, own.choice(near))
            if kind == 'walk-low':      # cell 5's store lands on the target cell's operand:
                base = regs['cs'] * 16      # spans from cell 5 to the target (stores from the
                target = next(a for a in starts if base + a >= low * 16)  # cells' bytes in a
                for k in range(0x40):   # plain window) and back (end before start: the RET
                    word(ram, ds + 0x3000 + 2 * k,  # plant, the target run from the cell cache)
                         starts[5] if k % 2 == 0 else target)
            if kind == 'walk-outside':  # ends past the cells' bytes (CS:AA34 on): a span
                for k in range(5, 0x400, 7):    # from a cell to one leaves before its RET
                    word(ram, ds + 0x3000 + 2 * k, CELLS[0] + 0x1815 + own.randrange(0x40))
            word(ram, ds + 0x4adc, max(0, left) + rng.randrange(growth) if clip != 3
                 else max(0, left - rng.randrange(1, 5)))
        yield f'synthetic-{index}-{kind}{"" if clip is None else f"-clip{clip}"}-cx{cx:x}', \
            O.CapturedRAM(bytes(ram), len(ram)), regs
        if kind == 'walk-switch' and cx == 40 and clip is None:
            # its near spans in 8000h are stored from the cells' bytes, leaving the cache
            # cold for the switch; in C000h (plain, walked) they warm it first
            word(ram, regs['cs'] * 16 + 0xb032, 0xc000)
            yield f'synthetic-{index}-walk-switch-high-cx{cx:x}', O.CapturedRAM(bytes(ram), len(ram)), regs


def captured():
    found = 0
    for m in ('m12-training-flight', 'm17-combat-film'):
        for k in range(4):
            path = ROOT / f'ref/dosbox/runs/native-{TAG}-{m}/trace/snap-entry{k}'
            if not path.exists():
                raise AssertionError(f'missing recorded entry {path} (tools/native_entries.py)')
            ram, regs = O.load_entry(path)
            found += 1
            yield str(path), ram, regs
            for cx in (0, 1, 0x2d89):
                yield f'{path}+cx={cx:x}', ram, dict(regs, cx=cx)
    assert found


@lru_cache(maxsize=1)
def program():
    p = emit.Program()
    assert FIRST in p.compute_rows, 'sprite_row row missing from hle.csv'
    assert not (p.live_in[FIRST] | set().union(*(p.live_in[(MODULE, e)] for e in RESUME))) & set(STATUS)
    # the root loop heads 236D2, 2376C and, the exit run through (hle.csv 0x237cf+), the
    # clipped loop's head 237CF again (resume 5; the native resumes there as id 1)
    assert p.compute_resumes[FIRST] == [(MODULE, e) for e in (*ENDPOINTS, 0x236d2, HEAD, CLIP)], \
        p.compute_resumes[FIRST]
    assert p.compute_bodies[FIRST].walks == ((MODULE, 0x23790), (MODULE, 0x23853))  # the walk loop's, the clipped loop's
    return p


@lru_cache(maxsize=1)
def cell_bytes():
    return O.cell_addresses(program(), B.LOADSEG)


EXPECTED = {}
CACHE = {}  # the cell cache at the generated body's endpoint, per case


def expected_for(name, ram, regs):
    if name not in EXPECTED:
        EXPECTED[name] = expect(ram, regs)
    return EXPECTED[name]


def s16(value):
    return value - 0x10000 if value & 0x8000 else value


def clipped_leaves(ram, r, flags):
    """Whether the native leaves at the clipped loop's head: DF set, more than 63 spans
    left (at the first visit: the span list from DS:49DAh reaches the bounds at 4ADAh),
    or the span at SI
    drawn (its colour not [497C], its clamped start not past [4ADC], its end not below
    0 or [4ADA]) with its start's cell outside the cells (CELLS) or its end's, where
    the RET goes, outside the cells' bytes (CS:921F..AA33)."""
    if flags & 0x400 or r['cx'] > 63:   # DF; the span list over the bounds
        return True
    ds, si = r['ds'] * 16, r['si']
    at = lambda k: wordat(ram, ds + ((si + k) & 0xffff))
    left, right = s16(wordat(ram, ds + 0x4ada)), s16(wordat(ram, ds + 0x4adc))
    if at(2) >> 8 == ram[ds + 0x497c]:
        return False
    start = s16(at(0))
    start = left if start < 0 or start < left else start
    end = s16(at(4))
    if start > right or end < 0 or end < left:
        return False
    cell = lambda x: (wordat(ram, ds + ((wordat(ram, ds + 0x4af8) + 2 * x) & 0xffff))
                      + wordat(ram, ds + 0x49ba)) & 0xffff
    ret = cell(right + 1 if end > right else end)
    return not CELLS[0] <= cell(start) <= CELLS[1] or not CELLS[0] <= ret < CELLS[0] + 0x1815


def expect(ram, regs):
    """The x86 from the entry to the row's tail, or to a loop head where the native
    leaves: the walk loop's (DF set, DX outside the cells: the generated dispatch) or
    the clipped loop's (clipped_leaves). A run from a head steps over its first
    instruction. `visits`: walk head visits, `clips`: clipped head visits."""
    cs, captured_bytes = regs['cs'], getattr(ram, 'captured_bytes', len(ram))
    holes = O.holes_of(ram)
    tail = (cs, ENDPOINTS[1] - OFF)
    head, clip = (cs, HEAD - OFF), (cs, CLIP - OFF)
    written, visits, clips = set(), 0, 0
    while True:
        e = O.run(ram, regs, tail, limit=LIMIT, returns=(clip, head), cells=cell_bytes())
        written |= e['writes']
        ram = O.CapturedRAM(e['ram'], captured_bytes, holes)
        if e['at'] not in (head, clip):
            return dict(e, writes=written, visits=visits, clips=clips)
        r = e['registers']
        if e['at'] == clip:
            clips += 1
            if clipped_leaves(ram, r, e['flags']):
                return dict(e, writes=written, visits=visits, clips=clips)
            after = (cs, CLIP + 3 - OFF)
            regs = dict(r, cs=cs, ip=CLIP - OFF, flags=e['flags'])
            e = O.run(ram, regs, after, limit=LIMIT, cells=cell_bytes())
            written |= e['writes']
            ram = O.CapturedRAM(e['ram'], captured_bytes, holes)
            regs = dict(e['registers'], cs=cs, ip=after[1], flags=e['flags'])
            continue
        visits += 1
        if e['flags'] & 0x400 or not CELLS[0] <= r['di'] <= CELLS[1]:
            return dict(e, writes=written, visits=visits, clips=clips)
        after = (cs, HEAD + 2 - OFF)
        regs = dict(r, cs=cs, ip=HEAD - OFF, flags=e['flags'])
        e = O.run(ram, regs, after, limit=LIMIT, cells=cell_bytes())
        written |= e['writes']
        ram = O.CapturedRAM(e['ram'], captured_bytes, holes)
        regs = dict(e['registers'], cs=cs, ip=after[1], flags=e['flags'])


@lru_cache(maxsize=1)
def program_image():
    """The generated program (every compute hook declines) with the walk's labels."""
    p = program()
    work = ROOT / 'tmp/sprite-row-generated'
    work.mkdir(parents=True, exist_ok=True)
    stubs = dict(B.STUB_AT)
    for service in sorted({p.hle[n][1] for n in p.compute_rows} - set(stubs)):
        stubs[service] = max(a for n, a in stubs.items() if n != 'rt_irq_pending'
                             and not n.startswith('rt_ems_cache_')) + 4
    with patch.dict(B.STUB_AT, stubs):
        binary, addresses = B.program_image(p, work, WALK)
    return binary, addresses, stubs


@lru_cache(maxsize=None)
def native(plant=None, predecessor='direct'):
    binary, addresses, stubs = program_image()
    work = ROOT / 'tmp/sprite-row-differential' / str(os.getpid())
    work.mkdir(parents=True, exist_ok=True)
    implementation = (ROOT / 'src/runtime/compute_sprite_row.s').read_text()
    if plant:
        old, new = PLANTS[plant]
        if implementation.count(old) != 1:
            raise ValueError(f'missing {plant} plant template')
        implementation = implementation.replace(old, new)
    implementation = '\n'.join(line for line in implementation.split('\n')
                               if not line.strip().startswith(('include', 'xdef', 'xref', 'section')))
    prefix = {'direct': [], 'jump': ['\tbra entry'],
              'call': ['\tbsr entry', '\tbra native_done'],
              'taken': ['\tcmp.w d0,d0', '\tbeq entry', '\tillegal'],
              'fall': ['\tcmp.w d0,d0', '\tbne native_done'],
              'indirect': ['\tlea entry,a0', '\tjmp (a0)'],
              'return': ['\tpea entry', '\trts']}[predecessor]
    source = [equates(), *(f'{n}\tequ\t${a:x}' for n, a in stubs.items()
                           if n not in WALK and n not in ('rt_hle_sprite_row', 'rt_hle_cell_patch')),
              *(f'{n}\tequ\t${addresses[n]:x}' for n in WALK),
              f'\torg ${B.SNIP:x}', '\tdc.l native_done', *prefix, 'entry:',
              f'\tmove.l #${CS:x},d6',
              '\tjsr rt_hle_sprite_row',
              '\trts' if predecessor == 'call' else '\tbra native_done',
              'native_done:', '\tnop', implementation]
    return B.D.assemble('\n'.join(source), work / f'native-{predecessor}-{plant}.bin')


def run(entries=False, plant=None, predecessor='direct'):
    p = program()
    prog, addresses, stubs = program_image()
    binary = native(plant, predecessor)
    cases = list(synthetic()) + (list(captured()) if entries else [])
    count = 0
    for name, ram, regs in cases:
        expected = expected_for(name, ram, regs) if admitted(regs, ram) else None
        for mode in ('live', 'store'):
            def check(ok, detail):
                if not ok:
                    raise SpriteMismatch(count + 1, (name, mode, detail))
            m = B.D.M68k(ram, stubs, {p.hle[n][1] for n in p.compute_rows})
            try:
                m.load(prog)
                m.e.write(B.SNIP, binary)
                m.extra_stops = {int.from_bytes(binary[:4], 'big'): 'native_done'}
                O.watch_native(m)
                reset = watch_reset(m, addresses)
                harness = O.EMSHarness(m, mode, O.entry_live(regs, False))
                flags = {f: regs['flags'] >> FLAG_BIT[f] & 1 for f in FLAGS}
                got, fl, fx, mem, outs, writes, info = m.run(B.SNIP + 4,
                    (regs, flags, regs['flags'] & 0xf000, regs['ip'], []), random.Random(41), irq=False)
                harness.fold()
                check(not info['err'] and not outs and not info['irq'], info)
                check(info['stop'] == 'native_done' and info['a7'] == B.D.STACK - 0x100, info)
                if expected is None:
                    check(m.r('d7') == 0, 'guard accepted')
                    check(all(got[k] == v for k, v in regs.items() if k in got), got)
                    check(not writes and m.gread(0, B.X.RAM) == bytes(ram), 'decline mutated')
                    check(not info['ems'], ('runtime called', info['ems']))
                    check(2 | fx | sum(fl[f] << FLAG_BIT[f] for f in FLAGS) == regs['flags'],
                          'decline flags')
                else:
                    at = expected['at'][1] + OFF
                    check(m.r('d7') == RESUME[at], ('resume', m.r('d7'), hex(at)))
                    got.update(cs=expected['at'][0], ip=expected['at'][1])
                    actual = dict(registers=got, flags=fx | sum(fl[f] << FLAG_BIT[f] for f in FLAGS),
                                  writes=writes, ram=m.gread(0, B.X.RAM),
                                  marks=O.marked(info['ems'], False))
                    # the cells' writes: a subset of the original's (a span stored from
                    # the cells' bytes makes no plant and restore; RAM is compared)
                    errors = O.compare(expected, actual, p.live_in[(MODULE, at)], code(p) - cell_bytes())
                    check(not errors, errors)
                    check(writes & cell_bytes() <= expected['writes'] & cell_bytes(), 'cell writes')
                    check(name not in CACHE or cached(cache(m, addresses), CACHE[name], reset,
                                                             writes & cell_bytes() == expected['writes'] & cell_bytes()), 'cell cache')
                count += 1
            finally:
                B.U.uc.uc_close(m.e.h)
    return count


def cache(m, addresses):
    """The cell walk's bookkeeping, `_cov` through `_plant`."""
    first = addresses['smc_walk_cov']
    return bytes(m.e.read(first, addresses['smc_walk_plant'] + 2 - first))


COVER = (CELLS[1] - CELLS[0] + 10 + 3) & ~3     # smc.py tables: `_cov`'s bytes


def watch_reset(m, addresses):
    """Whether the run sets `_plant` to FFFFh (valid, none planted): the walk's reset
    does it first, from the case's dropped cache (0)."""
    at, seen = addresses['smc_walk_plant'], []

    @O.U.MEM_CB
    def write(h, kind, addr, size, value, user):
        if addr == at and size == 2 and value & 0xffff == 0xffff:
            seen.append(True)
        return True

    m.reset_hook = (write, m.e.hook(O.U.HOOK_MEM_WRITE, write))     # kept alive
    return seen


def cached(native, generated, reset, every):
    """The native's cell cache is one the walk reaches on the generated body's calls
    less those of the spans stored from the cells' bytes (they leave it as it is):
    with every plant and restore made (`every`: no span stored from the bytes) the
    generated body's; never reset by the native, the case's dropped cache untouched
    (`_plant` 0, nothing covered); else each covered byte as the generated body's and
    `_plant` the same. `_tmp` is the decode's scratch where some span was not walked."""
    if every:
        return native == generated
    if not reset:
        return native[-2:] == b'\0\0' and not any(native[:COVER])
    return native[-2:] == generated[-2:] and all(
        not a or a == b for a, b in zip(native[:COVER], generated[:COVER]))


@lru_cache(maxsize=None)
def code(p):
    """Decoded instruction bytes and the cells (the plants' addresses)."""
    return O.code_addresses(p, B.SEG0) | cell_bytes()


def generated(entries=False):
    """S4: the declined generated body from the entry to the endpoint reached
    (a loop-head leave only at its first visit: the generated code runs on)."""
    p = program()
    binary, addresses, stubs = program_image()
    cases = list(synthetic()) + (list(captured()) if entries else [])
    count = 0
    for index, (name, ram, regs) in enumerate(cases):
        if not admitted(regs, ram):
            continue
        expected = expected_for(name, ram, regs)
        at = expected['at'][1] + OFF
        if at == HEAD and expected['visits'] > 1 or at == CLIP and expected['clips'] > 1:
            continue
        m = B.D.M68k(ram, stubs, {p.hle[n][1] for n in p.compute_rows})
        try:
            m.load(binary)
            m.extra_stops = {addresses[emit.label(MODULE, at)]: f'endpoint {at:x}'}
            O.watch_native(m)
            flags = {f: regs['flags'] >> FLAG_BIT[f] & 1 for f in FLAGS}
            got, fl, fx, mem, outs, writes, info = m.run(addresses[emit.label(*FIRST)],
                (regs, flags, regs['flags'] & 0xf000, regs['ip'], []), random.Random(41), irq=False)
            if info['err'] or outs or info['irq'] or info['stop'] != f'endpoint {at:x}':
                raise SpriteMismatch(index + 1, (name, info))
            got.update(cs=expected['at'][0], ip=expected['at'][1])
            actual = dict(registers=got, flags=fx | sum(fl[f] << FLAG_BIT[f] for f in FLAGS),
                          writes=writes, ram=m.gread(0, B.X.RAM), marks=O.marked(info['ems'], False))
            if errors := O.compare(expected, actual, p.live_in[(MODULE, at)], code(p)):
                raise SpriteMismatch(index + 1, (name, errors))
            CACHE[name] = cache(m, addresses)
            count += 1
        finally:
            B.U.uc.uc_close(m.e.h)
    return count


def paths(entries=False):
    """Every resume is reached by some admitted case, the walk loop runs (two spans
    or more), and the clipped loop runs to the row's tail over two spans or more."""
    reached, walked, clipped = set(), 0, 0
    for name, ram, regs in list(synthetic()) + (list(captured()) if entries else []):
        if admitted(regs, ram):
            e = expected_for(name, ram, regs)
            reached.add(e['at'][1] + OFF)
            walked += e['visits'] > 1
            clipped += e['clips'] > 1 and e['at'][1] + OFF == ENDPOINTS[1]
    assert reached == set(RESUME), sorted(map(hex, reached))
    assert walked, "no case walks two spans"
    assert clipped, "no clipped row runs two spans"


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--entries', action='store_true')
    ap.add_argument('--sabotage', action='store_true')
    ap.add_argument('--predecessors', action='store_true')
    ap.add_argument('--generated', action='store_true')
    args = ap.parse_args()
    reporting_controls()
    paths(args.entries)
    if args.generated or args.sabotage:
        print('sprite row:', generated(args.entries), 'generated original cases pass', flush=True)
    for predecessor in PREDECESSORS if args.predecessors else ('direct',):
        print('sprite row:', predecessor, run(args.entries, predecessor=predecessor),
              'original/guard cases pass', flush=True)
    if args.sabotage:
        for plant in PLANTS:
            try:
                run(plant=plant)
            except SpriteMismatch as error:
                print('sprite row:', plant, 'caught:', str(error)[:300], flush=True)
            else:
                raise AssertionError(plant + ' escaped')
