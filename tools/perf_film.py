#!/usr/bin/env python3
"""P8 frames fixture: the combat film (m17) or the intro's Star Destroyer scene on an
Amiga image (docs/perf-method.md).

  perf_film.py OUT [--scene film|sim|flight|fire|hyperspace|nebula|nebulae|explosion|intro|speech|zoom|crawl|at|laser] [--exe amiga/out/XWing.exe]
               [--elf amiga/out/XWing.elf] [--frames N] [--no-profile] [--cpu 68030]

The non-release image runs from a Shell under amiga/debug.sh with a KEYS script
(src/platform/amiga/amiga_platform.c): through the intro, registers the pilot LUKE,
opens the film room from the concourse, loads COMBAT.CLP (manifest/films.sha256,
placed beside the installation as reference/seeds.csv places it) and plays it; the
three O keys track Red 3, as m17. Keys up to the film's start wait for fields, each
just past its screen's measured readiness (KEYS below); from P on they wait for
published frames (`fN`, the guest's plat_present calls), so the window starts at the
same point of the film in every build. amiga/perf_film.gdb takes the field at each of the next FRAMES visits
to the flight's frame label from the script's mark, then a 100-field profile, which
tools/profile_report.py reports and which is then deleted.

--scene intro: no keys; the intro plays by itself. The mark is the 100th published frame
(plat_present call) after the Star Destroyer scene's load, the first frame interval over
60 fields after the 1250th frame, in the scene's slowest stretch. The scene's first frame
moves by a few frames from run to run (the 1300th or the 1302nd in two runs of one image,
MEASURED: the field of every plat_present call), so the mark counts from the load, not
from the start. The frames are the next FRAMES plat_present calls (default 30).

--scene speech: no keys; the intro's first Sound Blaster block of at least 1,000 bytes. The
mark is its amiga_audio_sb_block call (Audio.cpp), timed from entry to return by the beam
(VPOSR, VHPOSR) in colour clocks; no frames are counted, and the profile takes the 2
fields from the return (the player's fields). --sample-bytes N selects an exact block size.

--scene fire: the first historical mission's flight (FIRE_KEYS): the mark at field
10,700, 200 fields after the cockpit is up, then a laser shot (the left mouse button)
every 3 presents. --mark FIELD moves the mark; with --frames 0 the profile starts at
it (the flight's load: from the hangar at about field 8,251). Digital
sound effects need a game tree whose OPTIONS.CFG is FASTYES.CFG (XWING_GAME_DIR;
debug.sh's default has them off).

--scene flight: the first historical mission from cockpit entry, with no input
in flight. After the 300th flight poll, take a 100-field instruction profile.
Compare the DOS m13-mission-flight window, which also begins at poll 300.

--scene hyperspace: X-Wing mission 4 of 6 (HYPER_KEYS): the mark at field 9,600 in the
flight's load, the profile from the first frame after it (the cockpit up, the hyperspace
arrival starting) over 6 back-to-back captures of 100 fields, OUT/profile-1.bin to -6
(and .txt), "Hyperspace jump completed" within the fifth; CAPTURE lines in gdb.log.

--scene sim: the film room's Enter Sim (S) 5 frames into the playing combat film
(SIM_KEYS): flight from the film's own scene, the cockpit up by field 2,731; the mark
at field 2,900.

--captures N: N back-to-back captures of the scene's fields from its mark (OUT/profile-1.bin
onwards, CAPTURE lines in gdb.log), as --scene hyperspace has by default; --scene zoom
--captures 8 runs from the logo zoom on through the text crawl.

--scene at: no keys; the intro from field --at: the mark is the first published frame
from that field, the frames the next FRAMES plat_present calls (default 30).

--scene laser: no keys; the intro's laser fire after the TIE fighters' pass. The mark is the
third start of its 12,540-byte laser sample (amiga_audio_sb_block), which a run of frame
intervals of 16 and 17 fields followed (MEASURED: the field of every plat_present call;
5 fields before the scene). The intro's pace differs from run to run, so a field mark
(--scene at) can miss the scene.

--scene intro-full: play through m02i on the named PAL preset for --cpu (68030 or
68040). Buffer guest-copy and display stamps, Sound Blaster requests and six
screens. --intro-image DIR builds or reuses an isolated diagnostic image.
--mmu-off changes only that setting. --cpu-frequency HZ is a separate control.
--intro-profile captures the same spots with the supported 030 MMU-off profiler.
--intro-credits DOS_TRACE moves the three profile windows to the rolling credits.
--intro-handoff DOS_TRACE checks music and the copy-protection handoff. Use
--intro-skip-at FIELD to also test pressing Enter during the credits.
--intro-phases dumps frame readiness and display conversion stamps.
--intro-shot-work DOS_TRACE adds draw and PIT-pacing brackets over the four slow shots.
--intro-palette-work DOS_TRACE prices palette, draw and file work in the slow windows.
--intro-launch-work DOS_TRACE brackets launch and its hangar-prep control.
--intro-sprite-census DOS_TRACE counts native sprite work in DOS-matched windows.
--intro-sprite-window launch counts the launch and hangar-prep windows.
Use tools/frame_interval.py --intro --amiga OUT to compare the traces.

--scene zoom: no keys; the intro's STAR WARS logo zoom, after the LucasFilm logo. The
mark is the first call of the bitmap zoomer's draw. The frames are the next FRAMES
visits to that draw (default 30), from the large logo down.

--scene crawl: no keys; the intro's text crawl. The first scaled-row call marks the
scene, then the crawl's draw callback marks each of the next FRAMES complete frames.
--display-trace writes each present's rectangles and its C2P calls to OUT/gdb.log.

--scene nebulae: the owner's nebula film (NEBULAE.CLP, placed beside COMBAT.CLP) loaded
in the film room and playing, the mouse turning the camera onto the three nebulae
(NEBULAE_KEYS); the profile over 100 fields from the mark, with all three nebulae in view.

--scene explosion: the same film, the camera switched (C) and zoomed in (the left button),
then played (P): the profile over 100 fields from 6 frames after P, the explosion filling the view
(EXPLOSION_KEYS).

Output OUT/: gdb.log, fixture.gdb, frames.json (fields per frame, the frame-interval
median and spread in ms), profile.txt. Emulated fields, never wall time; the 68030
model: the shared cycle-exact preset a1200-030 (50 MHz 68030, data cache, 2 MB Chip,
8 MB Fast) without its MMU (--uae_mmu_model=0), unless --cpu says otherwise.
"""
import argparse
import json
import os
import shutil
import socket
import statistics
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import seeds  # noqa: E402

# Fields set from each screen's measured readiness (tools/route_shots.py's STEP log:
# the screen after each key) plus 50 to 150 fields; the host-timed loads move a
# checkpoint by 1 to 4 fields from run to run (MEASURED). No count of the guest's
# polling serves: it reads the mouse hundreds of times a field, the name field takes
# keys slower than one in 5 fields, and the concourse and the film room poll the
# keyboard only now and then. The intro's Enter (the logo up at 1,051), the
# registration's Enter (up at 1,597; it opens the name field), LUKE 20 fields apart,
# the pointer onto the pilot's door, the concourse (up by 2,031) Down Right Enter to the
# film room, Up Enter once "Load Mission Film" is open (by about 2,400), P after the
# film's load: it plays from field 2,651 (MEASURED; 5,500 with the earlier fields).
# Published frames from P on: O O O track Red 3; the mark starts the window.
COMMON = ("1100:enter,1650:enter,1700:l,1720:u,1740:k,1760:e,1780:enter,"
          "1800:mx-40,1801:my-40,1810:lmb")
KEYS = COMMON + (",2050:down,2070:right,2090:enter,2480:up,2500:enter,2650:p,"
                 "f60:o,f5:o,f5:o,f10:shot")
# A historical mission in flight (m08, m13): KEYS to the concourse, the historical
# combat door (right four times, enter), then left, right, enter in the briefing room,
# the combat briefing and the pilot assignment, at fields measured with the concourse
# at 3,252 (it is now up by 2,031, and the first key waits for its field);
# the cockpit is up by field 10,500 (MEASURED, tools/route_shots.py: briefing room
# 6,004, combat briefing 6,501, pilot assignment 7,352, hangar 8,251, the flight's
# load to 10,413).
# The mark at 10,700, then a laser shot (the left mouse button; space does not fire)
# every 3 presents.
FLIGHT_KEYS = (COMMON + ",3600:right,3700:right,3800:right,3900:right,4000:enter,"
               "6100:left,6200:right,6300:enter,7000:left,7100:right,7200:enter,"
               "7900:left,8000:right,8100:enter")
FIRE_KEYS = FLIGHT_KEYS + ",10700:shot" + ",f3:lmb" * 40

# The arrival from hyperspace at the start of X-Wing mission 4 of 6, "Beat The Odds"
# (owner, 2026-12-14): FIRE_KEYS' route with the historical room's mission row stepped to
# 4/6 (Right x4 to the craft row's right arrow, Down to the mission row's, Enter x3; Right
# to the right door, Enter), the briefing's keys 400 fields later (MEASURED,
# tools/route_shots.py: mission 4/6 by 6,453, its combat briefing up by 6,850, the cockpit
# with the hyperspace streaks at 9,803, the exterior views of the arrival, "Hyperspace jump
# completed" by 10,303). The mark during the flight's load; the profile from the first
# frame after it (the cockpit up) over 6 captures of 100 fields back to back.
HYPER_KEYS = (COMMON + ",3600:right,3700:right,3800:right,3900:right,4000:enter,"
              "6100:right,6150:right,6200:right,6250:right,6300:down,6350:enter,6400:enter,"
              "6450:enter,6600:right,6700:enter,7400:left,7500:right,7600:enter,"
              "8300:left,8400:right,8500:enter,9600:shot")

# The film room's Enter Sim (S) from the playing film: flight from the film's scene
# (target T/F1 Alpha 3), the cockpit up by field 2,731, S taken at 2,661 (MEASURED,
# tools/route_shots.py, two runs: the same scene, a field or two apart). The mark at
# 2,900, about 170 fields into the flight.
SIM_KEYS = COMMON + ",2050:down,2070:right,2090:enter,2480:up,2500:enter,2650:p,f5:s,2900:shot"

# Two scaled sprites, the X-Wing and a nebula (owner, 2026-12-09): the combat film loaded
# in the film room, not played; Up held to turn the camera above the ship, the nebulae to
# its top right at the turn's end, then Right held, the sprites turning. A key is held 5
# fields and the camera turns while it is down, so the turn is set by the fields of the
# presses, one each 6: Up at 2,703 to 2,805 (released at 2,810), Right from 2,811 (route
# scouted with tools/route_shots.py; the owner's choice of view). The mark at 2,828, the
# profile over the 62 fields to 2,890 while Right turns the view; no frame stops before it.
NEBULA_KEYS = (COMMON + ",2050:down,2070:right,2090:enter,2480:up,2500:enter"
               + "".join(f",{2703 + 6 * k}:up" for k in range(18))
               + "".join(f",{2811 + 6 * k}:right" for k in range(3)) + ",2828:shot"
               + "".join(f",{2829 + 6 * k}:right" for k in range(20)))

# The owner's nebula film (NEBULAE.CLP, ref/films/; owner, 2026-12-10): loaded in the film
# room (Down Enter Enter in Load Mission Film, COMBAT first in the list), it plays by itself.
# The mouse turns the camera as the owner did in the film's recording, one move a published
# frame (fN: the film's own frames, so a host-slowed load shifts the route, never cuts it):
# from 37 frames after the second Enter, 65 frames down (40 counts each; the owner set the
# count watching the run: the first nebula enters at the top), then right and up (40 and 20
# counts on alternate frames), all three nebulae in view from about 12 frames into that
# turn to the 56th (route scouted with tools/route_shots.py --film NEBULAE.CLP). The mark
# after the 12th, the profile over the 100 fields from it (one capture holds at most 100).
NEBULAE_KEYS = (COMMON + ",2050:down,2070:right,2090:enter,2480:down,2500:enter,2560:enter,f37:my+40"
                + ",f1:my+40" * 64 + ",f1:mx+40,f1:my-20" * 6 + ",f1:shot" + ",f1:mx+40,f1:my-20" * 34)

# Explosion sprites (owner, 2026-12-10): NEBULAE.CLP loaded as above; C once (the camera
# follows another X-Wing; the panel shows RED 3), the left button clicked each frame for 12
# frames (the camera zooms all the way in; the script clicks, it cannot hold), then P: the
# film plays and the explosion fills the view from about 6 frames on (route scouted with
# tools/route_shots.py --film NEBULAE.CLP; the owner watched it). The mark 6 frames after
# P, the profile over the 100 fields from it (one capture holds at most 100).
EXPLOSION_KEYS = (COMMON + ",2050:down,2070:right,2090:enter,2480:down,2500:enter,2560:enter,f37:c"
                  + ",f1:lmb" * 12 + ",f1:p,f6:shot")

# Per scene: the KEYS script, the milestone whose seed files are placed, the frame
# label (one visit per frame), the default frame count, the name printed and, for a
# window gdb finds itself, the commands that replace the wait for the KEYS mark.
SCENES = {
    "film": dict(keys=KEYS, seeds="m17-combat-film", label="FLT_1B7D2", frames=60, name="combat film"),
    "flight": dict(keys=FLIGHT_KEYS + ",8200:shot", seeds="m17-combat-film", label="FLT_1B7D2",
                   frames=300, name="historical mission, hands off"),
    "fire": dict(keys=FIRE_KEYS, seeds="m17-combat-film", label="FLT_1B7D2", frames=60,
                 name="historical mission, lasers firing"),
    "hyperspace": dict(keys=HYPER_KEYS, seeds="m17-combat-film", label="FLT_1B7D2", frames=1,
                       captures=6, name="X-Wing mission 4, the arrival from hyperspace"),
    "sim": dict(keys=SIM_KEYS, seeds="m17-combat-film", label="FLT_1B7D2", frames=60,
                name="Enter Sim from the combat film"),
    "nebula": dict(keys=NEBULA_KEYS, seeds="m17-combat-film", label="FLT_1B7D2", frames=0, fields=62,
                   name="film room, the X-Wing and a nebula turning"),
    "nebulae": dict(keys=NEBULAE_KEYS, seeds="m17-combat-film", films=["NEBULAE.CLP"], label="FLT_1B7D2",
                    frames=0, fields=100, name="the owner's nebula film, the camera turning with three nebulae in view"),
    "explosion": dict(keys=EXPLOSION_KEYS, seeds="m17-combat-film", films=["NEBULAE.CLP"], label="FLT_1B7D2",
                      frames=0, fields=100, name="the owner's nebula film, zoomed in on an explosion"),
    "intro": dict(keys="", seeds=None, label="plat_present", frames=30,
                  name="intro's Star Destroyer scene", mark="""\
break plat_present
set $prev = amiga_frames
while amiga_presents < 1250 || amiga_frames - $prev <= 60
  set $prev = amiga_frames
  continue
end
printf "SCENE_LOAD presents %u field %u\\n", amiga_presents, amiga_frames
set $n = 0
while $n < 100
  continue
  set $n = $n + 1
end
delete $bpnum
"""),
    "at": dict(keys="", seeds=None, label="plat_present", frames=30, name="intro from field --at", mark="""\
break plat_present
while amiga_frames < @AT@
  continue
end
delete $bpnum
"""),
    "laser": dict(keys="", seeds=None, label="plat_present", frames=30, name="intro's laser fire", mark="""\
break *amiga_audio_sb_block if *(unsigned *)($sp+8) == 12540
continue
continue
continue
delete $bpnum
"""),
    "zoom": dict(keys="", seeds=None, label="FE_16A42", frames=30, name="intro's logo zoom", mark="""\
break *FE_16A42
continue
delete $bpnum
"""),
    "crawl": dict(keys="", seeds=None, label="FE_7F54A", frames=30, name="intro's text crawl", mark="""\
break *FE_7FB5E
continue
delete $bpnum
"""),
    "speech": dict(keys="", seeds=None, label="amiga_audio_sb_block", frames=0, fields=2,
                   name="intro's first Sound Blaster block", mark="""\
break *amiga_audio_sb_block if *(unsigned *)($sp+8) >= 1000
continue
delete $bpnum
printf "SB_BLOCK linear %x length %u\\n", *(unsigned *)($sp+4), *(unsigned *)($sp+8)
set $ret = *(unsigned *)$sp
printf "SB_BEAM in %u %u %u\\n", amiga_frames, *(unsigned short *)0xdff004, *(unsigned short *)0xdff006
break *$ret
continue
printf "SB_BEAM out %u %u %u\\n", amiga_frames, *(unsigned short *)0xdff004, *(unsigned short *)0xdff006
delete $bpnum
"""),
}

DISPLAY_TRACE = """\
set $window = 0
break *plat_present
commands
  silent
  set $window = *(unsigned int *)($sp+4)
  set $rect = *(struct plat_rect **)($sp+8)
  set $rects = *(int *)($sp+12)
  printf "PRESENT %u field %u rectangles %d fallbacks %u\\n", amiga_presents + 1, amiga_frames, $rects, rt_vram_ds_falls
  set $i = 0
  while $i < $rects
    printf "RECT %u %u %u %u\\n", $rect[$i].x0, $rect[$i].y0, $rect[$i].x1, $rect[$i].y1
    set $i = $i + 1
  end
  continue
end
break *c2p_vga_030
commands
  silent
  if $window
    set $offset = $window + 1 - *(unsigned int *)($sp+4)
    printf "CONVERT %u field %u offset %d width %u rows %u\\n", amiga_presents, amiga_frames, $offset, *(unsigned int *)($sp+12), *(unsigned int *)($sp+16)
  end
  continue
end
"""


def share() -> Path:
    return Path(os.environ.get("AMIGA_SHARE") or Path.home() / ".local/share/amiga")


def check_emulator() -> str:
    """The FS-UAE build every P8 figure comes from (manifest/perf-tools.sha256, relative
    to ~/.local/share/amiga): the fs-uae on PATH must be it."""
    import hashlib
    digest, name = (ROOT / "manifest/perf-tools.sha256").read_text().split()
    found = shutil.which(os.environ.get("FSUAE") or "fs-uae")
    if not found or Path(found).resolve() != (share() / name).resolve():
        sys.exit(f"fs-uae on PATH is {found}, not {share() / name} (source amiga/env.sh)")
    if hashlib.sha256(Path(found).read_bytes()).hexdigest() != digest:
        sys.exit(f"{found} differs from manifest/perf-tools.sha256")
    return digest


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("out", type=Path)
    ap.add_argument("--exe", type=Path)
    ap.add_argument("--elf", type=Path)
    ap.add_argument("--scene", choices=(*SCENES, "intro-full"), default="film")
    ap.add_argument("--frames", type=int)
    ap.add_argument("--at", type=int, help="--scene at: the field the window starts at (the first frame from it)")
    ap.add_argument("--mark", type=int, help="--scene fire: the mark's field instead of 10,700 (with --frames 0 "
                    "the profile starts there: the flight's load, from the hangar at about field 8,251)")
    ap.add_argument("--sample-bytes", type=int, help="--scene speech: the Sound Blaster block's exact byte count")
    ap.add_argument("--captures", type=int,
                    help="back-to-back captures of the scene's fields from the mark (as --scene hyperspace's)")
    ap.add_argument("--cpu", default="68030")
    ap.add_argument("--no-profile", action="store_true")
    ap.add_argument("--display-trace", action="store_true",
                    help="log present rectangles and C2P calls before the profile")
    ap.add_argument("--keep-capture", action="store_true",
                    help="keep the instruction capture for profile analysis or cost calibration")
    ap.add_argument("--timeout", type=int, default=3600)
    ap.add_argument("--intro-image", type=Path, help="isolated image directory for --scene intro-full")
    ap.add_argument("--intro-profile", action="store_true", help="capture intro profiles on the 030 without MMU")
    ap.add_argument("--intro-phases", action="store_true", help="record intro frame readiness and conversion spans")
    ap.add_argument("--intro-cuts", type=Path, help="record scene cut brackets using the DOS cut trace for anchors")
    ap.add_argument("--intro-shot-work", type=Path, help="record draw and pacing brackets in the four slow intro shots")
    ap.add_argument("--intro-palette-work", type=Path, help="record palette, draw and file brackets in the slow windows")
    ap.add_argument("--intro-launch-work", type=Path, help="record launch callers and hangar-prep phases")
    ap.add_argument("--intro-sprite-census", type=Path, help="count rows, packets and EMS refills in the slow shots")
    ap.add_argument("--intro-sprite-window", choices=("slow", "launch"), default="slow")
    ap.add_argument("--intro-credits", type=Path, help="profile credits frames anchored to a full DOS intro trace")
    ap.add_argument("--intro-handoff", type=Path, help="check the credits music and copy-protection handoff")
    ap.add_argument("--intro-skip-at", type=int, help="press Enter on this field of a handoff run")
    ap.add_argument("--mmu-off", action="store_true", help="disable only the intro preset's MMU")
    ap.add_argument("--cpu-frequency", type=int, help="override only the intro preset's CPU frequency in Hz")
    args = ap.parse_args()
    if args.sample_bytes is not None and (args.scene != 'speech' or not 1 <= args.sample_bytes <= 65536):
        ap.error('--sample-bytes requires --scene speech and a length of 1–65536 bytes')
    if args.intro_sprite_window != "slow" and not args.intro_sprite_census:
        ap.error("--intro-sprite-window requires --intro-sprite-census")
    if args.scene == "intro-full":
        if args.cpu not in {"68030", "68040"}:
            ap.error("--scene intro-full requires --cpu 68030 or 68040")
        if args.cpu_frequency is not None and (args.cpu_frequency <= 0 or args.mmu_off):
            ap.error("--cpu-frequency must be positive and is a separate control from --mmu-off")
        if args.intro_profile and (args.cpu != "68030" or not args.mmu_off or args.no_profile):
            ap.error("--intro-profile requires --cpu 68030 --mmu-off and enables profiling")
        work_modes = sum(bool(trace) for trace in (args.intro_shot_work, args.intro_palette_work, args.intro_launch_work))
        if work_modes > 1 or work_modes and any((args.intro_cuts, args.intro_profile, args.intro_credits, args.intro_handoff)):
            ap.error("intro work probes use separate DOS anchors")
        if args.intro_sprite_census and any((args.intro_cuts, work_modes, args.intro_profile, args.intro_credits,
                                             args.intro_handoff)):
            ap.error("--intro-sprite-census uses its own DOS anchors and native counters")
        if args.intro_credits and (not args.intro_profile or args.intro_cuts):
            ap.error("--intro-credits requires --intro-profile and its own anchors")
        if args.intro_handoff and (args.intro_cuts or args.intro_profile):
            ap.error("--intro-handoff uses its own credits anchors")
        if args.intro_skip_at is not None and (not args.intro_handoff or args.intro_skip_at <= 0):
            ap.error("--intro-skip-at requires --intro-handoff and a positive field")
        if any(v is not None for v in (args.exe, args.elf, args.frames, args.at, args.mark, args.captures)) or args.display_trace:
            ap.error("--scene intro-full uses its own image and frame settings")
        from intro_amiga import capture
        try:
            return capture(args, check_emulator(), share())
        except ValueError as error:
            sys.exit(str(error))
    if any((args.intro_image, args.intro_profile, args.intro_phases, args.intro_cuts, args.intro_shot_work,
            args.intro_palette_work, args.intro_launch_work,
            args.intro_credits, args.intro_handoff, args.intro_sprite_census, args.intro_skip_at is not None,
            args.mmu_off, args.cpu_frequency is not None)):
        ap.error("intro timing controls require --scene intro-full")
    args.exe = args.exe or ROOT / "amiga/out/XWing.exe"
    args.elf = args.elf or ROOT / "amiga/out/XWing.elf"
    scene = SCENES[args.scene]
    if args.sample_bytes is not None:
        scene = dict(scene, name=f"intro's first {args.sample_bytes}-byte Sound Blaster block",
                     mark=scene['mark'].replace('>= 1000', f'== {args.sample_bytes}'))
    if args.mark is not None:
        if args.scene != "fire":
            sys.exit("--mark is for --scene fire")
        assert scene["keys"].count(",10700:shot") == 1
        scene = dict(scene, keys=scene["keys"].replace(",10700:shot", f",{args.mark}:shot"))
    args.frames = scene["frames"] if args.frames is None else args.frames
    emulator = check_emulator()
    out = args.out.resolve()
    if (out / "gdb.log").exists():
        sys.exit(f"{out} already measured; never overwrite a measurement")
    seed, run = out / "seed", out / "run"
    for d in (seed, run):
        d.mkdir(parents=True, exist_ok=True)
    if scene["seeds"]:
        seeds.place(seeds.files(scene["seeds"]), seed)
    seeds.place([seeds.pinned(name) for name in scene.get("films", [])], seed)
    keys = f"KEYS={scene['keys']}" if scene["keys"] else ""
    if len(keys) > 200:
        # the Shell refuses a long line (MEASURED: 635 characters "Command too long", 190
        # ran): the script from a file on the game's drive
        (seed / "KEYS.TXT").write_text(scene["keys"] + "\n")
        keys = "KEYS=@KEYS.TXT"
    capture = out / "profile.bin"
    text = (ROOT / "amiga/perf_film.gdb").read_text().replace("@FRAMES@", str(args.frames))
    text = text.replace("@FIELDS@", str(scene.get("fields", 100)))
    text = text.replace("@LABEL@", scene["label"])
    if args.display_trace:
        if not args.no_profile or args.frames < 2:
            ap.error("--display-trace needs --no-profile and at least two frames")
        first = text.index(f'break {scene["label"]}\nset $n = 0')
        last = text.index('delete $bpnum\n', first) + len('delete $bpnum\n')
        text = (text[:first] + DISPLAY_TRACE + 'set $draws = 0\n'
                + f'break {scene["label"]} if ($draws = $draws + 1) == {args.frames}\n'
                + 'continue\nprintf "DISPLAY_END draws %u field %u\\n", $draws, amiga_frames\n'
                + 'delete breakpoints\n' + text[last:])
    if "mark" in scene:
        wait = "break amiga_script_mark\ncontinue\ndelete $bpnum\n"
        assert text.count(wait) == 1
        text = text.replace(wait, scene["mark"].replace("@AT@", str(args.at)))
    if args.scene == "at" and args.at is None:
        sys.exit("--scene at needs --at FIELD")
    text = text.replace("@OUT@", os.path.relpath(capture, ROOT / "amiga"))
    if args.captures:
        scene = dict(scene, captures=args.captures)
    if args.no_profile:
        text = text.replace(f'monitor profile {scene.get("fields", 100)} "" "{os.path.relpath(capture, ROOT / "amiga")}"\n', "")
    elif scene.get("captures", 1) > 1:
        # back-to-back captures (one holds at most 100 fields): profile-1.bin onwards
        line = f'monitor profile {scene.get("fields", 100)} "" "{os.path.relpath(capture, ROOT / "amiga")}"\n'
        assert text.count(line) == 1
        text = text.replace(line, "".join(
            line.replace("profile.bin", f"profile-{k}.bin") + f'printf "CAPTURE {k} end field %u\\n", amiga_frames\n'
            for k in range(1, scene["captures"] + 1)))
    (out / "fixture.gdb").write_text(text)
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    env = dict(os.environ, DEBUG_PORT=str(port), FSUAE_PORT_PINNED="1", FSUAE_CLAIM_STRICT="1",
               AMIGA_CPU=args.cpu, XWING_ELF=str(args.elf.resolve()), XWING_ARGS=keys,
               XWING_SEED_DIR=str(seed), FSUAE_RUN=os.path.relpath(run, ROOT / "amiga"),
               # FS-UAE's profiler records no instruction on the 68030 MMU core
               # (AmigaXDev docs/reference/measurement-method.md); the game uses no MMU
               EXTRA_ARGS="--uae_mmu_model=0")
    if args.cpu == "68030":
        # the shared cycle-exact preset (AmigaXDev docs/reference/headless-fsuae.md):
        # without one FS-UAE's 68030 is not cycle-exact and its profiler records nothing
        env["AMIGA_SETUP"] = "a1200-030"
    for k in ("CPU", "FAST_KB", "FAST_MEMORY"):
        env.pop(k, None)
    with (out / "gdb.log").open("w") as log:
        try:
            r = subprocess.run([str(ROOT / "amiga/debug.sh"), "", str(out / "fixture.gdb"),
                                str(args.exe.resolve())], env=env, stdout=log, stderr=subprocess.STDOUT,
                               timeout=args.timeout, cwd=ROOT / "amiga")
        except subprocess.TimeoutExpired:
            # the timeout kills debug.sh only: stop its FS-UAE by the PID it recorded
            # (AmigaXDev's fsuae_common.sh), and gdb exits with its target
            subprocess.run(["bash", "-c", 'source "$1"; fsuae_kill_recorded "$2" fs-uae', "-",
                            str(share() / "fsuae_common.sh"), str(run.resolve() / "fsuae.pid")])
            sys.exit(f"perf_film: no window in {args.timeout} s; see {out / 'gdb.log'}")
    lines = (out / "gdb.log").read_text().splitlines()
    shutil.rmtree(run, ignore_errors=True)
    if r.returncode or "XWING_PERF_OK" not in lines:
        print("\n".join(lines[-15:]))
        sys.exit(f"perf_film: no window (exit {r.returncode}); see {out / 'gdb.log'}")
    if args.display_trace:
        presents = sum(x.startswith('PRESENT ') for x in lines)
        conversions = sum(x.startswith('CONVERT ') for x in lines)
        if not presents or not conversions or not any(x.startswith('DISPLAY_END ') for x in lines):
            sys.exit(f"perf_film: incomplete display trace; see {out / 'gdb.log'}")
        print(f"{scene['name']}, {presents} presents and {conversions} C2P calls; {out / 'gdb.log'}")
        return 0
    fields = [int(x.split()[-1]) for x in lines if x.startswith("FRAME ")]
    mark = next(int(x.split()[2]) for x in lines if x.startswith("WINDOW_MARK "))
    iv = [b - a for a, b in zip(fields, fields[1:])] or [0]     # --scene speech: no frames
    res = {"scene": args.scene, "exe": str(args.exe), "cpu": args.cpu, "fs-uae": emulator, "frames": args.frames, "mark_field": mark,
           "fields": fields, "intervals": iv, "median_ms": statistics.median(iv) * 20,
           "mean_ms": round(sum(iv) / len(iv) * 20, 1), "min_ms": min(iv) * 20, "max_ms": max(iv) * 20,
           "window_fields": fields[-1] - fields[0] if fields else 0}
    beam = {x.split()[1]: [int(v) for v in x.split()[2:]] for x in lines if x.startswith("SB_BEAM ")}
    if beam:
        # --scene speech: the call's emulated time from the beam (VPOSR, VHPOSR) at
        # its entry and its return, gdb's stops outside it; interrupts and DMA
        # inside it count, as on the machine. PAL: 227 colour clocks a line, a
        # field of 312 lines and a long one of 313; at most one field boundary.
        def clocks(v):
            return (((v[1] & 1) << 8) | v[2] >> 8) * 227 + (v[2] & 0xFF)
        cck = clocks(beam["out"]) - clocks(beam["in"])
        if beam["out"][0] != beam["in"][0] or cck < 0:
            cck += (313 if beam["in"][1] & 0x8000 else 312) * 227
        block = next(x.split() for x in lines if x.startswith("SB_BLOCK "))
        res["sb_block"] = {"linear": block[2], "length": int(block[4]), "colour_clocks": cck,
                           "us": round(cck / 3.546895, 1)}
        print(f"Sound Blaster block {block[2]}h, {block[4]} bytes: amiga_audio_sb_block "
              f"{cck} colour clocks, {res['sb_block']['us']} us")
    (out / "frames.json").write_text(json.dumps(res, indent=1) + "\n")
    print(f"{scene['name']}, {len(iv)} frame intervals from the mark: median {res['median_ms']} ms, "
          f"mean {res['mean_ms']} ms, {res['min_ms']}-{res['max_ms']} ms, "
          f"{res['window_fields']} fields")
    caps = [capture] if scene.get("captures", 1) == 1 else \
        [out / f"profile-{k}.bin" for k in range(1, scene["captures"] + 1)]
    for cap in caps:
        if not cap.exists():
            continue
        rep = subprocess.run([sys.executable, str(ROOT / "tools/profile_report.py"), str(cap),
                              str(args.elf), "--objdump", "m68k-amiga-elf-objdump",
                              "--count", scene["label"]], capture_output=True, text=True)
        txt = cap.with_suffix(".txt")
        txt.write_text(rep.stdout + rep.stderr)
        if rep.returncode:
            print(rep.stderr[-2000:])
            sys.exit("profile_report failed (capture kept)")
        if not args.keep_capture:
            cap.unlink()
        print(f"profile: {txt}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
