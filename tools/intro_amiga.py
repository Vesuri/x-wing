"""Build and run the Amiga arm of the full intro timing fixture."""

import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import socket
import subprocess
import sys

import intro_timing as intro
import intro_cuts

ROOT = Path(__file__).resolve().parents[1]


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def image(directory, cuts=(), cut_profile=False):
    files = [directory / 'out' / f'XWing.{ext}' for ext in ('exe', 'elf')]
    stamp = directory / 'image.json'
    cut_header = directory / 'intro_cuts.h'
    cut_text = 'static const uint32_t intro_cut_calls[] = {' + ', '.join(map(str, cuts)) + '};\n'
    if cut_profile:
        cut_text += '#define XWING_INTRO_CUT_PROFILE\n'
    elif cuts:
        cut_text += ''.join(f'/* {module}+{address:05x} {name} */\n'
                            for module, address, name in intro_cuts.POINTS)
    if directory.exists():
        if not stamp.is_file() or json.loads(stamp.read_text()) != [sha(f) for f in files]:
            raise ValueError(f'{directory}: incomplete or changed intro image')
        if cut_header.is_file() != bool(cuts) or (cuts and cut_header.read_text() != cut_text):
            raise ValueError(f'{directory}: build a new intro image for this observer configuration')
        return files
    directory.mkdir(parents=True)
    subprocess.run(['make', 'gen-fresh'], cwd=ROOT, check=True)
    sys.path.insert(0, str(ROOT))
    from translator import emit, gen

    points = {(intro.FRONTEND, offset): i for i, offset in enumerate(intro.CALL + intro.COPY)}
    if cuts:
        cut_header.write_text(cut_text)
        if not cut_profile:
            points.update({(module, address): i for i, (module, address, _) in enumerate(intro_cuts.POINTS, 4)})
    gen.generate(directory / 'gen', program=emit.Program(diagnostic_hooks=points))
    calls = ', '.join(str(ordinal) for _, ordinal, _, _ in intro.SHOTS)
    (directory / 'intro_shots.h').write_text(f'static const uint32_t intro_shot_calls[] = {{{calls}}};\n')
    (directory / 'Makefile').symlink_to(ROOT / 'amiga/Makefile')
    make = ['make', '-C', str(directory), f'REPO={ROOT}', f'GEN={directory / "gen"}', f'INTRO_TIMING={directory}']
    if cuts:
        make.append('INTRO_CUTS=1')
    subprocess.run(make, check=True)
    stamp.write_text(json.dumps([sha(f) for f in files]) + '\n')
    return files


def capture(args, emulator, shared):
    from dos_reference import CONFIGURED_SB, verify_installed

    out = args.out.resolve()
    image_dir = args.intro_image.resolve() if args.intro_image else out / 'image'
    if not all(p.is_relative_to(ROOT / 'tmp') for p in (out, image_dir)):
        raise ValueError('keep the intro captures and image under the ignored tmp/ directory')
    relative = os.path.relpath(out, ROOT / 'amiga')
    if not re.fullmatch(r'[\w./-]+', relative, re.ASCII):
        raise ValueError('use ASCII letters, numbers, dots, dashes or underscores in the GDB output path')
    out.mkdir(parents=True)
    cuts = intro_cuts.bounds(args.intro_cuts) if args.intro_cuts else ()
    cut_profile = bool(cuts and args.intro_profile)
    cut_trace = bool(cuts and not cut_profile)
    exe, elf = image(image_dir, cuts, cut_profile)
    if args.intro_phases or cut_trace:
        symbols = subprocess.check_output(['m68k-amiga-elf-objdump', '-t', str(elf)], text=True)
        if not re.search(r'\bintro_conversion_count$', symbols, re.M):
            raise ValueError(f'{image_dir}: build a new intro image for the phase observer')
    run, game = out / 'run', out / 'game'
    source = CONFIGURED_SB / 'XWING'
    verify_installed(source, 'sb')
    shutil.copytree(source, game)
    (game / 'OPTIONS.CFG').write_bytes((game / 'FASTYES.CFG').read_bytes())

    profile = ''
    if args.intro_profile:
        # Take whole fields after the GDB stop at each anchor.
        mark = 'intro_cut_mark' if cut_profile else 'intro_profile_mark'
        index = 'intro_cut_index + 1' if cut_profile else 'intro_shot_count'
        profile = f'''break *{mark}
commands
  silent
  eval "monitor profile 100 \\"\\" \\"{relative}/profile-%u.bin\\"", {index}
  continue
end'''
    phases = ''
    if args.intro_phases or cut_trace:
        phases = f'''  dump binary memory {relative}/ready.bin &intro_ready_stamps &intro_ready_stamps[intro_copy_count]
  dump binary memory {relative}/conversions.bin &intro_conversions &intro_conversions[intro_conversion_count]
  printf "INTRO_PHASES %u\\n", intro_conversion_count'''
    if cut_trace:
        phases += f'''
  if intro_cut_count == 0 || intro_cut_index != {len(cuts)}
    printf "INTRO incomplete cut observer\\n"
    quit 1
  end
  dump binary memory {relative}/cuts.bin &intro_cuts &intro_cuts[intro_cut_count]
  printf "INTRO_CUTS %u\\n", intro_cut_count'''
    fixture = out / 'fixture.gdb'
    text = (ROOT / 'amiga/perf_intro.gdb').read_text()
    fixture.write_text(text.replace('@OUT@', relative).replace('@SHOTS@', str(len(intro.SHOTS)))
                       .replace('@PROFILE@', profile).replace('@PHASES@', phases))
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        port = str(sock.getsockname()[1])
    setup = {'68030': 'a1200-030', '68040': 'a1200-040'}[args.cpu]
    extra = '--uae_mmu_model=0' if args.mmu_off else ''
    if args.cpu_frequency:
        extra = f'--uae_cpu_frequency={args.cpu_frequency}'
    env = dict(os.environ, DEBUG_PORT=port, FSUAE_PORT_PINNED='1', FSUAE_CLAIM_STRICT='1',
               AMIGA_SETUP=setup, AMIGA_CPU=args.cpu, XWING_ELF=str(elf), XWING_ARGS='',
               XWING_GAME_DIR=str(game), XWING_SEED_DIR='', XWING_WORKBENCH='',
               FSUAE_RUN=os.path.relpath(run, ROOT / 'amiga'), EXTRA_ARGS=extra, WARP='0', NTSC='0')
    print(f'intro timing on {setup} {extra} in {out}', flush=True)
    with (out / 'gdb.log').open('w') as log:
        try:
            result = subprocess.run([str(ROOT / 'amiga/debug.sh'), '', str(fixture), str(exe)],
                                    env=env, cwd=ROOT / 'amiga', stdout=log, stderr=subprocess.STDOUT,
                                    timeout=args.timeout)
        except subprocess.TimeoutExpired:
            subprocess.run(['/bin/bash', '-c', 'source "$1"; fsuae_kill_recorded "$2" fs-uae', '-',
                            str(shared / 'fsuae_common.sh'), str(run / 'fsuae.pid')], check=False)
            raise ValueError(f'{out}: no intro endpoint within the timeout') from None
    lines = (out / 'gdb.log').read_text().splitlines()
    if result.returncode or not any(line.startswith('INTRO_OK ') for line in lines):
        raise ValueError(f'{out}: intro failed\n' + '\n'.join(lines[-15:]))
    metadata = dict(setup=setup, extra=extra, fs_uae=emulator, image=sha(exe), profile=args.intro_profile)
    (out / 'intro.json').write_text(json.dumps(metadata, indent=2) + '\n')
    intro.read_amiga(out)
    if args.intro_profile:
        frames = intro_cuts.FRAMES if cuts else tuple(shot[0] for shot in intro.SHOTS)
        for i, frame in enumerate(frames, 1):
            path = out / f'profile-{i}.bin'
            with (out / f'profile-frame-{frame}.txt').open('w') as report:
                subprocess.run([sys.executable, str(ROOT / 'tools/profile_report.py'), str(path), str(elf),
                                '--entries', str(image_dir / 'gen')], stdout=report, check=True)
    return 0
