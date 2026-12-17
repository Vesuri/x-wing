"""Exact original REP decoder slices, used only by diagnostic replay builds.

Copied from Secret Weapons of the Luftwaffe's tests/rep_replay.py (commit pinned in
manifest/references.tsv) and adapted: no compute objects or joystick wrapper. DOSBox-X
restarts a REP instruction when its cycle slice ends (dosbox-x-xwing-rep-chunks.patch,
trace/rep.csv), so an interrupt taken inside one lands at a slice boundary; the host
replays those boundaries at the REP's poll point (tests/host_run.py).

The diagnostic image's generated directory is a build product, `make gen-rep`'s
build/gen-rep (`--generate`): the program with a REP hook at every REP instruction
among its poll points, numbered in label order (rep-points.txt), one image for every
reference (the tracer records each REP at a poll point from the run's start, so a hook
a trace has no slice for is never reached). host_image links it, refusing it stale,
so a selection comparing generated directories (`x86tr affected --gen build/gen
--gen build/gen-rep`) sees a change to the diagnostic lowering."""
from array import array
import csv
from dataclasses import dataclass
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from translator import cfg, emit, fresh, gen

ROOT = Path(__file__).resolve().parents[1]
GEN_REP = ROOT / 'build/gen-rep'
POINTS = 'rep-points.txt'
FIELDS = ('module', 'offset', 'service', 'hits', 'cx', 'si', 'di',
          'end_cx', 'end_si', 'end_di', 'restart')


@dataclass(frozen=True)
class Chunk:
    label: str
    service: int
    hits: int
    start: tuple
    end: tuple
    restart: bool


class Chunks:
    """The slices in packed arrays (m13 records 12 million; as Chunk objects they
    take 6 GB): a Chunk is built when read."""

    def __init__(self):
        self.names: list[str] = []
        self.ids: dict[str, int] = {}
        self.label = array('H')
        self.service = array('Q')
        self.hits = array('I')
        self.regs = array('H')       # cx si di end_cx end_si end_di per slice
        self.restart = array('B')

    def append(self, label, service, hits, start, end, restart):
        if label not in self.ids:
            self.ids[label] = len(self.names)
            self.names.append(label)
        self.label.append(self.ids[label])
        self.service.append(service)
        self.hits.append(hits)
        self.regs.extend(start + end)
        self.restart.append(restart)

    def __len__(self):
        return len(self.label)

    def __getitem__(self, i):
        if not 0 <= i < len(self.label):
            raise IndexError(i)
        r = self.regs[6 * i:6 * i + 6]
        return Chunk(self.names[self.label[i]], self.service[i], self.hits[i],
                     tuple(r[:3]), tuple(r[3:]), bool(self.restart[i]))

    def __iter__(self):
        return (self[i] for i in range(len(self)))


def read(trace, required=False):
    path = trace / 'rep.csv'
    if not path.exists():
        if required:
            raise ValueError('required REP metadata is missing')
        return Chunks()
    result = Chunks()
    labels = {}
    with path.open() as f:
        rows = csv.DictReader(f)
        if tuple(rows.fieldnames or ()) != FIELDS:
            raise ValueError('REP metadata schema differs')
        for r in rows:
            values = [int(r[k], 0) for k in FIELDS[1:]]
            off, service, hits, cx, si, di, end_cx, end_si, end_di, restart = values
            if min(values) < 0 or max(values[3:9]) > 65535 or restart not in (0, 1):
                raise ValueError(f'invalid REP metadata: {r}')
            if end_cx > cx or restart and not 0 < end_cx < cx:
                raise ValueError(f'invalid REP progress: {r}')
            key = (r['module'], off)
            if key not in labels:
                labels[key] = emit.label(r['module'], off)
            result.append(labels[key], service, hits, (cx, si, di), (end_cx, end_si, end_di),
                          bool(restart))
    # an empty file is a record: the tracer writes the header only with --rep-chunks,
    # and a run with no REP at a poll point (m00-entry) records no slice
    return result


def compact(chunks):
    """Lossless runs of adjacent identical slice steps; boundaries stay exact."""
    groups = []
    for c in chunks:
        if groups:
            a, n = groups[-1]
            delta = tuple((y - x) & 65535 for x, y in zip(a.start, a.end))
            expected = tuple((x + n * d) & 65535 for x, d in zip(a.start, delta))
            if (a.restart and c.restart and n < 65535 and a.label == c.label and
                    a.service == c.service and a.hits + n == c.hits and
                    c.start == expected and
                    tuple((y - x) & 65535 for x, y in zip(c.start, c.end)) == delta):
                groups[-1] = (a, n + 1)
                continue
        groups.append((c, 1))
    return groups


def points(out=GEN_REP):
    """The diagnostic image's REP hooks, in hook order (build/gen-rep/rep-points.txt)."""
    path = out / POINTS
    if not path.exists():
        raise SystemExit(f'{path}: missing (make gen-rep)')
    return [w for w in path.read_text().split('\n') if w and not w.startswith('#')]


def own_digest():
    """This file's digest, in rep-points.txt: the hook set it chooses is not in the G1
    inputs digest."""
    return hashlib.sha256(Path(__file__).read_bytes()).hexdigest()


def stale(out=GEN_REP):
    if not (out / POINTS).exists():
        return [f'{out}: missing']
    if (out / POINTS).read_text().split('\n')[0] != f'# rep_replay {own_digest()}':
        return [f'{out / POINTS}: tests/rep_replay.py changed']
    return fresh.stale(out, gen.inputs_digest)


class Replay:
    def __init__(self, chunks, labels=None):
        self.chunks = chunks
        recorded = set(chunks.names if isinstance(chunks, Chunks) else {c.label for c in chunks})
        self.labels = points() if labels is None else labels
        if not recorded <= set(self.labels):
            raise ValueError('REP metadata outside the diagnostic image\'s REP points: '
                             + ', '.join(sorted(recorded - set(self.labels))[:5]))
        self.index = 0
        self.active = False

    def checkpoint(self, point, registers, service, visits, done):
        if self.index == len(self.chunks):
            raise ValueError('unrecorded REP execution')
        c = self.chunks[self.index]
        if not 0 <= point < len(self.labels) or self.labels[point] != c.label:
            raise ValueError(f'REP point differs at slice {self.index}')
        if service != c.service or visits != c.hits + 1:
            raise ValueError(f'REP epoch/visit differs at slice {self.index}: '
                             f'{service}/{visits} != {c.service}/{c.hits + 1}')
        if not self.active:
            if registers != c.start:
                raise ValueError(f'REP entry differs at slice {self.index}: {registers} != {c.start}')
            self.active = True
        if done or c.restart and registers[0] == c.end[0]:
            if registers != c.end or bool(done) == c.restart:
                raise ValueError(f'REP end differs at slice {self.index}: {registers} != {c.end}')
            self.index += 1
            self.active = False
            return c.restart
        if registers[0] < c.end[0]:
            raise ValueError(f'REP passed recorded endpoint at slice {self.index}')
        return False

    def complete(self):
        if self.active or self.index != len(self.chunks):
            raise ValueError(f'REP slices incomplete: {self.index}/{len(self.chunks)}')


def generate(out=GEN_REP):
    """build/gen-rep: the generated program with a REP hook at every REP instruction
    among the poll points (emit.Program diagnostic_reps), hook n the n-th label in
    order; rep-points.txt lists them. Written aside and moved into place."""
    if not stale(out):
        return points(out)
    units = cfg.build()
    heads = emit.Program(units).loop_heads
    nodes = sorted(n for n in heads if units[n[0]].insns[n[1]].rep)
    labels = sorted(emit.label(*n) for n in nodes)
    by_label = {emit.label(*n): n for n in nodes}
    hooks = {by_label[lab]: k for k, lab in enumerate(labels)}
    program = emit.Program(units, diagnostic_reps=hooks)
    if not set(hooks) <= program.loop_heads:
        raise ValueError('REP hooks outside the original poll set')
    side = out.with_name(f'{out.name}.{os.getpid()}')
    if side.exists():
        shutil.rmtree(side)
    if out.exists():        # the generator's per-function cache reuses the bodies
        shutil.copytree(out, side)
    gen.generate(side, program=program)
    (side / POINTS).write_text(f'# rep_replay {own_digest()}\n' + ''.join(lab + '\n' for lab in labels))
    old = out.with_name(f'{out.name}.old.{os.getpid()}')
    if out.exists():
        out.rename(old)
    side.rename(out)
    if old.exists():
        shutil.rmtree(old)
    return labels


def host_image(labels):
    """Link the diagnostic REP image (build/gen-rep) with the unchanged host runtime.
    `labels`: the REP points the run replays, all among the image's."""
    problems = stale()
    if problems:
        raise SystemExit('; '.join(problems[:3]) + ' (make gen-rep)')
    if not set(labels) <= set(points()):
        raise SystemExit('REP points outside build/gen-rep (make gen-rep)')
    final, objects = host_key()
    if (final / 'xwing.elf').exists():
        return final / 'xwing.elf'
    return build_host_image(final, objects)


def host_key():
    """The diagnostic image's directory, named by a digest of all it is built from, and
    the runtime objects it links."""
    objects = [ROOT / 'build/host' / (p.stem + '.o') for p in sorted((ROOT / 'src/runtime').glob('*.c'))]
    objects += [ROOT / 'build/host' / n for n in ('host_s.o', 'host.o', 'rt_entry.o', 'compute_screen.o', 'compute_palette.o', 'compute_sprite.o', 'compute_crawl.o', 'compute_spans.o', 'compute_walk.o', 'compute_sprite_row.o', 'compute_vertex.o', 'compute_edges.o', 'compute_coverage.o', 'compute_stars.o', 'compute_opl.o', 'compute_proximity.o', 'compute_objscan.o', 'compute_getc.o', 'compute_chunk.o')]
    inputs = sorted(GEN_REP.iterdir()) + objects
    digest = hashlib.sha256()
    digest.update(os.environ.get('XWING_VRAM_PLANT', '').encode())   # lower.py VRAM_PLANT
    for p in inputs:
        digest.update(p.name.encode()); digest.update(p.read_bytes())
    return ROOT / 'tmp/rep-host' / digest.hexdigest()[:20], objects


def build_host_image(final, objects):
    # built aside and renamed: runs on one build/gen-rep may build the same image at once
    out = final.with_name(f'{final.name}.{os.getpid()}')
    elf = out / 'xwing.elf'
    shutil.copytree(GEN_REP, out / 'gen')      # what was linked (tools/cost_meter.py plant)
    sys.path.insert(0, str(ROOT / 'tools'))
    import assemble_gen
    vasm = str(os.environ.get('VASM') or Path.home() / '.local/vasmm68k_mot')
    assemble_gen.assemble(out / 'gen', out / 'program.o', ['-DXWING_SYNC=1'], vasm=vasm)
    # The host hook supplies the result in the argument slot; no guest work here.
    (out / 'rep.s').write_text(' section .text,code\n xdef rt_replay_rep\nrt_replay_rep:\n rts\n')
    subprocess.run([vasm, '-quiet', '-m68020', '-Felf', '-o', str(out / 'rep.o'),
                    str(out / 'rep.s')], check=True)
    toolchain = Path(os.environ.get('AMIGA_TOOLCHAIN') or Path.home() / '.local/opt')
    subprocess.run([str(toolchain / 'bin/m68k-amiga-elf-ld'), '-Ttext=0x10000', '-e', '_start',
                    f'-Map={out / "xwing.map"}', '-o', str(elf), *(str(p) for p in objects), str(out / 'program.o'),
                    str(out / 'rep.o')], check=True)
    try:
        out.rename(final)
    except OSError:  # another run renamed its identical build first
        shutil.rmtree(out)
    return final / 'xwing.elf'


if __name__ == '__main__':
    if sys.argv[1:] != ['--generate']:
        raise SystemExit('usage: rep_replay.py --generate   (make gen-rep: build/gen-rep)')
    print(f'{GEN_REP.relative_to(ROOT)}: {len(generate())} REP points')
