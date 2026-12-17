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
import intro_sprite_census

ROOT = Path(__file__).resolve().parents[1]


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def image(directory, cuts=(), marks_only=False, work_points=(), sprite_headers=()):
    files = [directory / 'out' / f'XWing.{ext}' for ext in ('exe', 'elf')]
    stamp = directory / 'image.json'
    cut_header = directory / 'intro_cuts.h'
    sprite_files = [directory / f'intro_sprite.{ext}' for ext in ('h', 'i')]
    work = bool(work_points)
    dac_probe = f'#define INTRO_DAC_OUT {intro_cuts.DAC_OUT if not work else 0xffffffff}u\n'
    points_for_cuts = work_points or intro_cuts.POINTS
    cut_text = 'static const uint32_t intro_cut_calls[] = {' + ', '.join(map(str, cuts)) + '};\n'
    if marks_only:
        cut_text += '#define XWING_INTRO_CUT_PROFILE\n'
    elif cuts:
        wide_hangar = 0xffffffff if work else intro_cuts.FRAMES.index(intro_cuts.WIDE_HANGAR)
        cut_text += f'#define INTRO_WIDE_HANGAR {wide_hangar}u\n'
        cut_text += f'#define INTRO_DETAIL_FIRST {len(points_for_cuts) if work else intro_cuts.DETAIL_FIRST}u\n'
        cut_text += f'#define INTRO_DETAIL_END {len(points_for_cuts) if work else intro_cuts.DETAIL_END}u\n'
        cut_text += dac_probe
        cut_text += ''.join(f'/* {module}+{address:05x} {name} */\n'
                            for module, address, name in points_for_cuts)
        cut_text += ''.join(f'#define INTRO_{name.upper()} {i}u\n'
                            for i, name in enumerate(intro_cuts.PLATFORM_POINTS, len(points_for_cuts)))
    if directory.exists():
        if not stamp.is_file() or json.loads(stamp.read_text()) != [sha(f) for f in files]:
            raise ValueError(f'{directory}: incomplete or changed intro image')
        if cut_header.is_file() != bool(cuts) or (cuts and cut_header.read_text() not in
                                                 (cut_text, cut_text.replace(dac_probe, ''))):
            raise ValueError(f'{directory}: build a new intro image for this observer configuration')
        if tuple(path.read_text() for path in sprite_files if path.is_file()) != sprite_headers:
            raise ValueError(f'{directory}: build a new intro image for this sprite census')
        return files
    directory.mkdir(parents=True)
    subprocess.run(['make', 'gen-fresh'], cwd=ROOT, check=True)
    sys.path.insert(0, str(ROOT))
    from translator import emit, gen

    points = {(intro.FRONTEND, offset): i for i, offset in enumerate(intro.CALL + intro.COPY)}
    if cuts:
        cut_header.write_text(cut_text)
        if not marks_only:
            points.update({(module, address): i for i, (module, address, _) in enumerate(points_for_cuts, 4)})
    gen.generate(directory / 'gen', program=emit.Program(diagnostic_hooks=points))
    calls = ', '.join(str(ordinal) for _, ordinal, _, _ in intro.SHOTS)
    (directory / 'intro_shots.h').write_text(f'static const uint32_t intro_shot_calls[] = {{{calls}}};\n')
    (directory / 'Makefile').symlink_to(ROOT / 'amiga/Makefile')
    make = ['make', '-C', str(directory), f'REPO={ROOT}', f'GEN={directory / "gen"}', f'INTRO_TIMING={directory}']
    if cuts:
        make.append('INTRO_CUTS=1')
    if sprite_headers:
        for path, content in zip(sprite_files, sprite_headers):
            path.write_text(content)
        make.append('INTRO_SPRITE_CENSUS=1')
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
    frames = intro_cuts.FRAMES if cuts else tuple(shot[0] for shot in intro.SHOTS)
    work_trace = args.intro_shot_work or args.intro_palette_work or args.intro_launch_work
    work_points = ()
    if work_trace:
        dos, _ = intro_cuts.read_dos(work_trace)
        if args.intro_launch_work:
            ranges = intro_cuts.interval_bounds(dos, intro_cuts.LAUNCH_FRAMES)
            work_points = intro_cuts.LAUNCH_POINTS
        elif args.intro_palette_work:
            ranges = intro_cuts.palette_bounds(dos)
            work_points = intro_cuts.PALETTE_POINTS
        else:
            ranges = intro_cuts.shot_bounds(dos)
            work_points = intro_cuts.SHOT_POINTS
        cuts = tuple(i for lo, hi in ranges for i in range(lo, hi))
    if args.intro_credits or args.intro_handoff:
        _, dos, _ = intro.read_dos(args.intro_credits or args.intro_handoff)
        anchors = intro.anchors(dos)
        frames = intro.CREDIT_PROFILES if args.intro_credits else (2332, 2344, 3488)
        cuts = tuple(anchors[frame] for frame in frames)
    cut_profile = bool(cuts and args.intro_profile)
    cut_trace = bool(cuts and not (cut_profile or args.intro_handoff))
    sprite_headers = ()
    sprite_windows = intro_sprite_census.WINDOWS
    if args.intro_sprite_census:
        _, dos, _ = intro.read_dos(args.intro_sprite_census)
        if args.intro_sprite_window == 'launch':
            sprite_windows = intro_sprite_census.LAUNCH_WINDOWS
        sprite_headers = intro_sprite_census.headers(dos, sprite_windows)
    exe, elf = image(image_dir, cuts, cut_profile or bool(args.intro_handoff), work_points, sprite_headers)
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
        if not work_trace and re.search(r'\bintro_dac_steps$', symbols, re.M):
            phases += f'''
  dump binary memory {relative}/dac-uploads.bin &intro_dac_steps[0][0] &intro_dac_steps[0][intro_dac_count[0]]
  dump binary memory {relative}/dac-shown.bin &intro_dac_steps[1][0] &intro_dac_steps[1][intro_dac_count[1]]
  printf "INTRO_DAC_STEPS %u %u\\n", intro_dac_count[0], intro_dac_count[1]'''
    if sprite_headers:
        count = len(sprite_windows)
        phases += f'''
  if intro_sprite_window != {count}
    printf "INTRO incomplete sprite census\\n"
    quit 1
  end
  dump binary memory {relative}/sprite-census.bin &intro_sprite_rows &intro_sprite_rows[{count}]
  printf "INTRO_SPRITE_CENSUS %u\\n", intro_sprite_window'''
    fixture = out / 'fixture.gdb'
    text = (ROOT / 'amiga/perf_intro.gdb').read_text()
    handoff = (ROOT / 'amiga/perf_credits.gdb.in').read_text() if args.intro_handoff else ''
    skip = args.intro_skip_at is not None
    arguments = f'KEYS={args.intro_skip_at}:shot,{args.intro_skip_at}:enter' if skip else ''
    shots = (f'intro_shot_count < {len(intro.SHOTS) - 1}' if skip
             else f'intro_shot_count != {len(intro.SHOTS)}')
    fixture.write_text(text.replace('@PROFILE@', profile + handoff)
                       .replace('@FINISH@', 'continue' if handoff else 'quit 0')
                       .replace('@OUT@', relative).replace('@SHOT_CHECK@', shots)
                       .replace('@SKIP@', str(int(skip))).replace('@PHASES@', phases))
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        port = str(sock.getsockname()[1])
    setup = {'68030': 'a1200-030', '68040': 'a1200-040'}[args.cpu]
    extra = '--uae_mmu_model=0' if args.mmu_off else ''
    if args.cpu_frequency:
        extra = f'--uae_cpu_frequency={args.cpu_frequency}'
    env = dict(os.environ, DEBUG_PORT=port, FSUAE_PORT_PINNED='1', FSUAE_CLAIM_STRICT='1',
               AMIGA_SETUP=setup, AMIGA_CPU=args.cpu, XWING_ELF=str(elf), XWING_ARGS=arguments,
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
    if args.intro_handoff and not any(line.startswith('CREDITS_HANDOFF ') for line in lines):
        raise ValueError(f'{out}: credits did not reach copy protection')
    _, copies, _, _, _ = intro.read_amiga(out, allow_prefix=skip)
    if args.intro_handoff or args.intro_credits or work_trace or args.intro_sprite_census:
        intro.check_sequence(dos[:len(copies)] if skip else dos, copies)
    metadata = dict(setup=setup, extra=extra, fs_uae=emulator, image=sha(exe), profile=args.intro_profile)
    (out / 'intro.json').write_text(json.dumps(metadata, indent=2) + '\n')
    if args.intro_profile:
        for i, frame in enumerate(frames, 1):
            path = out / f'profile-{i}.bin'
            with (out / f'profile-frame-{frame}.txt').open('w') as report:
                subprocess.run([sys.executable, str(ROOT / 'tools/profile_report.py'), str(path), str(elf),
                                '--entries', str(image_dir / 'gen')], stdout=report, check=True)
    return 0
