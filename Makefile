SHELL := /bin/bash
.DEFAULT_GOAL := help
ENV := . amiga/env.sh &&

.PHONY: release-gen help verify-input extract-original-data reference check dos-emulator dos-disks dos-install dos-configure dos-configure-sb dos-reference dos-run dos-play map ghidra test-x86 dos-oracle gen gen-check gen-fresh gen-rep test-m68k host test-host amiga amiga-sync test-amiga test-amiga-live test-amiga-audio t-sfx-capture t-sab-sfx-capture t-amiga-sfx t-resume-plants t-sab-resume t-vram-ds-plant t-joystick t-sab-joystick t-amiga-input t-sab-amiga-input sound-reference sound-fm gates-audio amiga-release whdload test-whdload test-release-workbench test-save-exit install-data test-install-data release release-check release-repro publish
help:
	@echo 'make verify-input           verify the staged demo archive'
	@echo 'make extract-original-data  extract both forks into tmp/runtime-data'
	@echo 'make reference              boot System 7.5.5 on a Quadra 700 and run the demo'
	@echo 'make check                  verify the inputs and shared compiler access'
	@echo 'make dos-emulator           build the scripted DOSBox-X (tools/patches)'
	@echo 'make dos-disks              extract the five DOS floppy images into tmp/dos/disks'
	@echo 'make dos-install            run the original installer into tmp/dos/installed'
	@echo 'make dos-configure          select AdLib in the installer; tmp/dos/configured/XWING (pinned set only)'
	@echo 'make dos-configure-sb       select SoundBlaster; tmp/dos/configured-sb/XWING (the setup every build runs on)'
	@echo 'make dos-reference          run and check every milestone (reference/milestones.csv)'
	@echo 'make dos-run RUN=n ARGS=..  one traced run (tools/pc_run.py) in ref/dosbox/runs/n'
	@echo 'make dos-play               play on a period 386, copy protection answered'
	@echo 'make map                    static and live map of the newest milestone set (tmp/sweep)'
	@echo 'make ghidra                 Ghidra project per code unit in tmp/ghidra-proj'
	@echo 'make dos-oracle             build the unpatched debug DOSBox-X for the RETF oracle'
	@echo 'make test-x86               gate 3: decoder cross-check, Unicorn differential, sabotage'
	@echo 'make gen                    translate the in-scope modules -> build/gen (audit, coverage)'
	@echo 'make gen-check              G1: headers, digests and byte-identical regeneration of build/gen'
	@echo 'make gen-fresh              G1 headers and digests only (what make host and make amiga run)'
	@echo 'make gen-rep                the host lockstep diagnostic REP generation, build/gen-rep (make host)'
	@echo 'make t-assemble-gen         the generated object (tools/assemble_gen.py): unit order, cache (t-sab-assemble-gen: plants)'
	@echo 'make test-m68k              gate 4: gen-check, then 68020 differential, blocks, guards, sabotage'
	@echo 'make host                   link generated program + runtime for Unicorn 68020 -> build/host/xwing.elf'
	@echo 'make test-host              gate 5 host: lockstep to m01 against its host reference (tests/host_run.py)'
	@echo 'make t-resume-M             host lockstep to flight milestone M from its save at the flight start (else from boot, saving)'
	@echo 'make t-resume-plants        a resume refuses changes to what ran before its save (no host run)'
	@echo 'make t-vram-ds-plant         the video DS fallback carries m01 planted, caught planted off'
	@echo 'make t-sab-resume           a resume with an EMS mapping or a file position left out must diverge'
	@echo 'make amiga                  the A1200 image -> amiga/out/XWing.exe (SYNC=1: amiga-sync)'
	@echo 'make test-amiga             gate 5: m01 replayed on the 68030 model (A1200 chipset, FS-UAE + GDB capture; AMIGA_CPU)'
	@echo 'make test-amiga-live        the production image runs to the m01 label in real time (no compare)'
	@echo 'make test-amiga-audio       the production image plays music past the m01 label (key-ons, renders, restarts)'
	@echo 'make sound-reference        milestone runs with the OPL log; Nuked OPL WAVs in tmp/sound'
	@echo 'make sound-fm               the FM re-hoster's Paula WAVs beside them'
	@echo 'make t-amiga-sfx            the effects in flight: the m12 Amiga replay with capture and player (no host check)'
	@echo 'make gates-audio            every sound check and its sabotage'
	@echo 'make amiga-release          the stripped release image -> amiga/out/XWing-release.exe'
	@echo 'make whdload                assemble the WHDLoad slaves into build/whdload/'
	@echo 'make test-whdload           the release slave on the 68030: smoke, boot, load, run'
	@echo 'make test-release-workbench the installed X-Wing.info started by Workbench on the 68030'
	@echo 'make test-save-exit         a pilot saved and the game left by its exit, on the 68030'
	@echo 'make install-data           build X-WingInstallData (host and Amiga) into build/install-data/'
	@echo 'make test-install-data      helper vs the DOS install: sources, refusals, cleanup'
	@echo 'make release                package and audit dist/X-Wing-$$(cat VERSION).lha (clean tree only)'
	@echo 'make release-check          audit the existing archive again'
	@echo 'make publish [PUBLISH=1]    tag the version and publish the archive on GitHub (dry run without PUBLISH=1)'
	@echo 'make release-repro          a second clean release build gives the same stripped image'

verify-input:
	@shasum -a 256 -c manifest/originals.sha256

extract-original-data: verify-input
	@$(ENV) python3 tools/extract_original_data.py

reference:
	@$(ENV) python3 tools/run_reference.py

check: verify-input
	@$(ENV) m68k-amiga-elf-gcc --version | head -1

dos-emulator:
	@tools/build_dosbox_x.sh

dos-disks: verify-input
	@$(ENV) python3 tools/dos_reference.py disks

dos-install: dos-disks
	@$(ENV) python3 tools/dos_reference.py install

dos-configure:
	@$(ENV) python3 tools/dos_reference.py configure

dos-configure-sb:
	@$(ENV) python3 tools/dos_reference.py configure-sb

dos-reference:
	@$(ENV) python3 tools/reference.py

dos-run:
	@$(ENV) python3 tools/pc_run.py $(RUN) $(ARGS)

dos-play:
	@$(ENV) python3 tools/dos_reference.py play

map:
	@$(ENV) python3 tools/overlay_check.py $(MAP_ARGS)
	@$(ENV) python3 tools/sweep.py --annotations $(MAP_ARGS)
	@$(ENV) python3 tools/code_writes.py $(MAP_ARGS)
	@$(ENV) python3 tools/surface.py $(MAP_ARGS) > tmp/sweep/surface.md
	@$(ENV) python3 tools/census.py $(MAP_ARGS) > tmp/sweep/census.md
	@echo 'MAP PASS: tmp/sweep/surface.md, tmp/sweep/census.md'

ghidra:
	@$(ENV) python3 tools/ghidra_import.py

# Gate 3 (copied from Secret Weapons of the Luftwaffe's Makefile): each check logs to
# tmp/test/<name>.log and prints one status line; the differential runs in shards.
# half the cores (AGENTS.md): other projects share the machine
JOBS ?= $(shell n=$$(sysctl -n hw.ncpu 2>/dev/null || nproc); echo $$(( n > 1 ? n / 2 : 1 )))
RUN = @mkdir -p tmp/test; if $(ENV) $(2) > tmp/test/$(1).log 2>&1; then echo "ok    $(1)"; \
	else echo "FAIL  $(1) (tmp/test/$(1).log)"; tail -n 15 tmp/test/$(1).log; exit 1; fi
SHARDS = forms.0/4 forms.1/4 forms.2/4 forms.3/4 space.0/1 boundary.0/1 blocks.0/1
X86_TESTS = t-decode $(subst /,-of-,$(SHARDS:%=t-x86-%)) t-sab-x86 t-oracle-boundary \
	t-sab-oracle-boundary t-oracle-exception-writes t-sab-oracle-exception-writes \
	t-dosbox-retf t-sab-dosbox-retf

# The boundary corpus and t-dosbox-retf need the debug DOSBox-X (make dos-oracle).
test-x86:
	@$(MAKE) -s -k -j$(JOBS) $(X86_TESTS)

t-decode:
	$(call RUN,decode,python3 tests/test_decode.py)
# t-x86-<corpus>.<k>-of-<n>: one shard of a differential corpus
CORPUS = $(word 1,$(subst ., ,$*))
SHARD = $(subst -of-,/,$(word 2,$(subst ., ,$*)))
t-x86-%:
	$(call RUN,x86-$*,python3 tests/x86_diff.py --only $(CORPUS) --shard $(SHARD))
t-sab-x86:
	$(call RUN,sabotage-x86,python3 tests/x86_sabotage.py)
t-oracle-boundary:
	$(call RUN,oracle-boundary,python3 tests/test_oracle_boundary.py)
t-sab-oracle-boundary:
	$(call RUN,sabotage-oracle-boundary,python3 tests/test_oracle_boundary.py --sabotage)
t-oracle-exception-writes:
	$(call RUN,oracle-exception-writes,python3 tests/test_oracle_exception_writes.py)
t-sab-oracle-exception-writes:
	$(call RUN,sabotage-oracle-exception-writes,python3 tests/test_oracle_exception_writes.py --sabotage)
t-dosbox-retf:
	$(call RUN,dosbox-retf,python3 tests/test_dosbox_retf.py)
t-sab-dosbox-retf:
	$(call RUN,sabotage-dosbox-retf,python3 tests/test_dosbox_retf.py --sabotage)

dos-oracle:
	@tools/build_dosbox_x_debug.sh

# Gate 4 (copied from Secret Weapons of the Luftwaffe's Makefile). The checks run in
# parallel after the one writer of build/gen (gen-check, which regenerates and
# compares). The boundary shard records its x86 side for the sabotage plants.
M68K_TESTS = $(subst /,-of-,$(SHARDS:%=t-m68k-%)) t-blocks t-guards t-sab-m68k \
	t-compute-contract t-sab-compute-contract t-compute-code-writes t-sab-compute-code-writes \
	t-screen-compare t-sab-screen-compare t-intro-palette t-sab-intro-palette t-sprite-decode t-sab-sprite-decode t-sprite-draw t-sab-sprite-draw t-mirror-span t-sab-mirror-span t-zoom-draw t-sab-zoom-draw t-crawl-row t-sab-crawl-row t-span-walk t-sab-span-walk t-sprite-row t-sab-sprite-row t-cell-patch t-sab-cell-patch t-vertex-transform t-sab-vertex-transform t-edge-project t-sab-edge-project t-coverage-scan t-sab-coverage-scan t-starfield t-sab-starfield t-opl-wait t-sab-opl-wait t-proximity t-sab-proximity t-object-scan t-sab-object-scan t-getc-loop t-sab-getc-loop t-chunk-copy t-sab-chunk-copy t-irq-rows t-sab-irq-rows
gen:
	@$(ENV) python3 -m translator.gen
# The generated program's object (tools/assemble_gen.py): units in link order, kept by
# what vasm reads; the sabotage plants keys ignoring the text or the flags and a link
# without the section order.
t-assemble-gen:
	$(call RUN,assemble-gen,python3 tests/test_assemble_gen.py)
t-sab-assemble-gen:
	$(call RUN,sabotage-assemble-gen,python3 tests/test_assemble_gen.py --sabotage)
# translator/ is AmigaXDev's shared x86 translator, vendored unedited (translator/VENDOR):
# x86tr verify fails a local edit.
gen-check:
	@$(ENV) python3 -m amigaxdev.x86tr verify .
	@$(ENV) python3 -m translator.check gen --regen
# The image builds need only fresh, unedited build/gen (G1 headers and digests);
# the byte-identical regeneration is gen-check's, run by test-m68k.
gen-fresh:
	@$(ENV) python3 -m translator.check gen
test-m68k: gen
	@$(MAKE) -s gen-check
	@$(MAKE) -s -k -j$(JOBS) $(M68K_TESTS)
t-m68k-%:
	$(call RUN,m68k-$*,python3 tests/m68k_diff.py --only $(CORPUS) --shard $(SHARD))
t-m68k-boundary.0-of-1:
	$(call RUN,m68k-boundary.0-of-1,python3 tests/m68k_diff.py --only boundary --shard 0/1 \
		--record tmp/test/x86-side-boundary.pkl)
t-blocks:
	$(call RUN,blocks,python3 tests/m68k_blocks.py)
t-guards:
	$(call RUN,guards,python3 tests/test_guards.py)
t-sab-m68k: t-m68k-boundary.0-of-1
	$(call RUN,sabotage-m68k,python3 tests/m68k_sabotage.py)
# P8 step 13, hand natives: the compute-row contract and its oracle (copied from Secret
# Weapons of the Luftwaffe; tools/compute_oracle.py). The contract's emission case needs
# build/gen (make gen).
t-compute-contract:
	$(call RUN,compute-contract,python3 tests/test_compute_contract.py)
t-sab-compute-contract:
	$(call RUN,sabotage-compute-contract,python3 tests/test_compute_contract.py --sabotage)
t-compute-code-writes:
	$(call RUN,compute-code-writes,python3 tests/test_compute_code_writes.py)
t-sab-compute-code-writes:
	$(call RUN,sabotage-compute-code-writes,python3 tests/test_compute_code_writes.py --sabotage)
# The first native (annotations/hle.csv screen_compare, src/runtime/compute_screen.s)
# against the original on the recorded entries (tools/native_entries.py ccopy, the
# row's oracle) and synthetic cases; its plants.
t-screen-compare:
	$(call RUN,screen-compare,python3 tests/test_screen_compare.py)
t-sab-screen-compare:
	$(call RUN,sabotage-screen-compare,python3 tests/test_screen_compare.py --sabotage)
t-intro-palette:
	$(call RUN,intro-palette,python3 tests/test_intro_palette.py)
t-sab-intro-palette:
	$(call RUN,sabotage-intro-palette,python3 tests/test_intro_palette.py --sabotage)
# The intro's sprite decoder (sprite_decode, src/runtime/compute_sprite.s) likewise
# (tools/native_entries.py sprite).
t-sprite-decode:
	$(call RUN,sprite-decode,python3 tests/test_sprite_decode.py)
t-sab-sprite-decode:
	$(call RUN,sabotage-sprite-decode,python3 tests/test_sprite_decode.py --sabotage)
# FLIGHT's line loop and scanline walk (span_walk, src/runtime/compute_walk.s with the
# span sorts of compute_spans.s, a row with exits and entries) likewise: steps chained
# to the frame's end from the recorded m12 and m17 lines, synthetic cases, declines.
t-span-walk:
	$(call RUN,span-walk,python3 tests/test_span_walk.py)
t-sab-span-walk:
	$(call RUN,sabotage-span-walk,python3 tests/test_span_walk.py --sabotage)
# The intro's unclipped sprite draw (sprite_draw) and the bitmap zoomer's draw (zoom_draw),
# both in src/runtime/compute_sprite.s, likewise: the recorded intro entries, synthetic
# sprites (and the zoomer's tables), the exits, the declines, and plants in the native.
t-sprite-draw:
	$(call RUN,sprite-draw,python3 tests/test_sprite_draw.py)
t-sab-sprite-draw:
	$(call RUN,sabotage-sprite-draw,python3 tests/test_sprite_draw.py --sabotage)
t-mirror-span:
	$(call RUN,mirror-span,python3 tests/test_mirror_span.py)
t-sab-mirror-span:
	$(call RUN,sabotage-mirror-span,python3 tests/test_mirror_span.py --sabotage)
t-zoom-draw:
	$(call RUN,zoom-draw,python3 tests/test_zoom_draw.py)
t-sab-zoom-draw:
	$(call RUN,sabotage-zoom-draw,python3 tests/test_zoom_draw.py --sabotage)
# The crawl's scaled bitmap row against the DOS entries and arithmetic boundaries.
t-crawl-row:
	$(call RUN,crawl-row,python3 tests/test_crawl_row.py)
t-sab-crawl-row:
	$(call RUN,sabotage-crawl-row,python3 tests/test_crawl_row.py --sabotage)
# FLIGHT's scaled sprite row (sprite_row, src/runtime/compute_sprite_row.s, the cell walk
# called with RET plants) likewise: synthetic cells and rows, the recorded m12 and m17 entries.
t-sprite-row:
	$(call RUN,sprite-row,python3 tests/test_sprite_row.py --generated --predecessors --entries)
t-sab-sprite-row:
	$(call RUN,sabotage-sprite-row,python3 tests/test_sprite_row.py --sabotage)
# FLIGHT's cell operand patcher (cell_patch, the same file, the cells' store hooks)
# likewise: synthetic point lists and caches, the recorded m12 and m17 entries.
t-cell-patch:
	$(call RUN,cell-patch,python3 tests/test_cell_patch.py --generated --predecessors --entries)
t-sab-cell-patch:
	$(call RUN,sabotage-cell-patch,python3 tests/test_cell_patch.py --sabotage)
# FLIGHT's vertex transform (vertex_transform, src/runtime/compute_vertex.s) likewise:
# synthetic vertex lists, the recorded m12 and m17 entries.
t-vertex-transform:
	$(call RUN,vertex-transform,python3 tests/test_vertex_transform.py)
t-sab-vertex-transform:
	$(call RUN,sabotage-vertex-transform,python3 tests/test_vertex_transform.py --sabotage)
# FLIGHT's edge projection (edge_project, src/runtime/compute_edges.s) likewise: synthetic
# polygons, the recorded m12 and m17 entries, each endpoint and exit.
t-edge-project:
	$(call RUN,edge-project,python3 tests/test_edge_project.py)
t-sab-edge-project:
	$(call RUN,sabotage-edge-project,python3 tests/test_edge_project.py --sabotage)
# FLIGHT's coverage scan (coverage_scan, src/runtime/compute_coverage.s) likewise: synthetic
# scenes on the recorded m17 entry, the declines, and plants in the native.
t-coverage-scan:
	$(call RUN,coverage-scan,python3 tests/test_coverage_scan.py)
t-sab-coverage-scan:
	$(call RUN,sabotage-coverage-scan,python3 tests/test_coverage_scan.py --sabotage)
# FLIGHT's starfield (starfield, src/runtime/compute_stars.s) likewise: the recorded m12
# and m17 entries, synthetic scenes on the m17 one, the declines, and plants in the native.
t-starfield:
	$(call RUN,starfield,python3 tests/test_starfield.py)
t-sab-starfield:
	$(call RUN,sabotage-starfield,python3 tests/test_starfield.py --sabotage)
# The music driver's waits after its OPL port writes (opl_wait, src/runtime/compute_opl.s)
# likewise: the recorded m12 and m17 entries at each LOOP, synthetic counts, the declines.
t-opl-wait:
	$(call RUN,opl-wait,python3 tests/test_opl_wait.py)
t-sab-opl-wait:
	$(call RUN,sabotage-opl-wait,python3 tests/test_opl_wait.py --sabotage)
# FLIGHT's proximity test (proximity, src/runtime/compute_proximity.s) likewise: the
# recorded m13 and m17 entries, synthetic positions and sizes, the declines.
t-proximity:
	$(call RUN,proximity,python3 tests/test_proximity.py)
t-sab-proximity:
	$(call RUN,sabotage-proximity,python3 tests/test_proximity.py --sabotage)
# FLIGHT's object scan (object_scan, src/runtime/compute_objscan.s) likewise: the
# recorded m14 and m17 entries, synthetic records for each filter, the declines.
t-object-scan:
	$(call RUN,object-scan,python3 tests/test_object_scan.py)
t-sab-object-scan:
	$(call RUN,sabotage-object-scan,python3 tests/test_object_scan.py --sabotage)
# FLIGHT's file loader's byte loop (getc_loop, src/runtime/compute_getc.s) likewise: the
# recorded m12 and m17 entries, synthetic counts, streams and destinations, the declines.
t-getc-loop:
	$(call RUN,getc-loop,python3 tests/test_getc_loop.py)
t-sab-getc-loop:
	$(call RUN,sabotage-getc-loop,python3 tests/test_getc_loop.py --sabotage)
# FLIGHT's resource reader's chunk copy (chunk_copy, src/runtime/compute_chunk.s) likewise:
# the recorded m12 entries, synthetic counts, first bytes and destinations, the declines.
t-chunk-copy:
	$(call RUN,chunk-copy,python3 tests/test_chunk_copy.py)
t-sab-chunk-copy:
	$(call RUN,sabotage-chunk-copy,python3 tests/test_chunk_copy.py --sabotage)
# The I2 proof's compute-row check with a row's excluded classes (annotations/hle.csv
# excludes, translator/irq.py check_rows): the sprite decoder's copy admitted by G alone.
t-irq-rows:
	$(call RUN,irq-rows,python3 tests/test_irq_rows.py)
t-sab-irq-rows:
	$(call RUN,sabotage-irq-rows,python3 tests/test_irq_rows.py --sabotage)

# P5: the generated program with the runtime for Unicorn 68020 (tests/host_run.py),
# copied from Secret Weapons of the Luftwaffe's host build. XWING_SYNC: poll checks
# at the sync points; interrupts are replayed there.
CROSS     = $${AMIGA_TOOLCHAIN}/bin/m68k-amiga-elf-
VASMELF   = $${VASM} -quiet -m68020 -Felf -x -nowarn=62
# XWING_RESUME and one section per function and object: the resume's fingerprints
# (tests/host_resume.py) compare what ran before a save by input section.
RT_CFLAGS = -m68020 -O2 -ffreestanding -nostdlib -fomit-frame-pointer \
	-fno-tree-loop-distribute-patterns -Wall -Wextra -Werror -Isrc/runtime -DXWING_SYNC \
	-DXWING_RESUME -ffunction-sections -fdata-sections
RUNTIME_C = $(wildcard src/runtime/*.c)
HOST_OBJ  = build/host/host_s.o build/host/host.o build/host/rt_entry.o build/host/compute_screen.o build/host/compute_palette.o build/host/compute_sprite.o build/host/compute_crawl.o build/host/compute_spans.o build/host/compute_walk.o build/host/compute_sprite_row.o build/host/compute_vertex.o build/host/compute_edges.o build/host/compute_coverage.o build/host/compute_stars.o build/host/compute_opl.o build/host/compute_proximity.o build/host/compute_objscan.o build/host/compute_getc.o build/host/compute_chunk.o \
	$(patsubst src/runtime/%.c,build/host/%.o,$(RUNTIME_C)) build/host/program.o

# each generated file its own unit, an unchanged one from build/asm-cache (tools/assemble_gen.py)
build/host/program.o: build/gen/program.s $(wildcard build/gen/*.s) tools/assemble_gen.py
	@$(ENV) python3 tools/assemble_gen.py build/gen $@ -DXWING_SYNC=1
build/host/rt_entry.o: src/runtime/rt_entry.s
	@mkdir -p $(dir $@)
	@$(ENV) $(VASMELF) -Isrc/runtime -o $@ $<
# the native compute rows (annotations/hle.csv kind compute) on the generated equates
build/host/compute_%.o: src/runtime/compute_%.s build/gen/equates.i
	@mkdir -p $(dir $@)
	@$(ENV) $(VASMELF) -Ibuild/gen -o $@ $<
build/host/host_s.o: src/platform/host/host.s
	@mkdir -p $(dir $@)
	@$(ENV) $(VASMELF) -o $@ $<
build/host/host.o: src/platform/host/host.c src/runtime/runtime.h src/runtime/platform.h
	@mkdir -p $(dir $@)
	@$(ENV) $(CROSS)gcc $(RT_CFLAGS) -c -o $@ $<
build/host/%.o: src/runtime/%.c src/runtime/runtime.h src/runtime/platform.h
	@mkdir -p $(dir $@)
	@$(ENV) $(CROSS)gcc $(RT_CFLAGS) -c -o $@ $<
build/host/xwing.elf: $(HOST_OBJ)
	@$(ENV) $(CROSS)ld -Ttext=0x10000 -e _start -Map=$(@:.elf=.map) -o $@ $(HOST_OBJ)
host: gen-fresh gen-rep build/host/xwing.elf
# The host lockstep's diagnostic REP image's generated directory (tests/rep_replay.py):
# build/gen with a REP hook at every REP poll point, regenerated when stale; x86tr
# affected compares it with --gen build/gen-rep.
gen-rep:
	@$(ENV) python3 tests/rep_replay.py --generate

HOST_MILESTONES = m01-logo
t-host-%:
	$(call RUN,host-$*,python3 tests/host_run.py --milestone $*)
test-host: host
	@$(MAKE) -s -k -j$(JOBS) $(HOST_MILESTONES:%=t-host-%) t-poll-sets t-sab-poll-sets \
		t-joystick t-sab-joystick t-amiga-input t-sab-amiga-input t-host-m06j-joystick-calibrated
# The gameport (tests/test_joystick_replay.py): the recording's reader and replay, the key
# actions, and the runtime's model answering the stick's reference cycles; host lockstep
# through the stick's calibration (m06j-joystick-calibrated, its column joystick).
t-joystick:
	$(call RUN,joystick,python3 tests/test_joystick_replay.py)
t-sab-joystick:
	$(call RUN,sabotage-joystick,python3 tests/test_joystick_replay.py --sabotage)
# Input.cpp on the host compiler against modelled CIA-A, JOY0DAT/JOY1DAT, POTINP, POT1DAT
# and POTGO (tests/test_amiga_input.py): keyboard, mouse, the digital and analog sticks.
t-amiga-input:
	$(call RUN,amiga-input,python3 tests/test_amiga_input.py)
t-sab-amiga-input:
	$(call RUN,sabotage-amiga-input,python3 tests/test_amiga_input.py --sabotage)
# A reference recorded with other poll points stands where its run reached none that
# differs (tests/host_run.py poll_problems; build/poll-sets, make gen).
t-poll-sets:
	$(call RUN,poll-sets,python3 tests/test_poll_sets.py)
t-sab-poll-sets:
	$(call RUN,sabotage-poll-sets,python3 tests/test_poll_sets.py --sabotage)
# The video DS fallback's control (owner decision 2026-11-23, translator-design D9):
# an image leaving the game's ES stores unmarked as DS's, so m01's drawing reaches
# the screen only through the fallback; caught when the fallback is planted off.
t-vram-ds-plant: host
	$(call RUN,vram-ds-plant,XWING_VRAM_PLANT=es python3 tests/host_run.py --milestone m01-logo --vram-ds-plant)
# The effect capture (src/runtime/sfx.c): host lockstep from the start to its return
# at the music driver's init (before m01's logo), compared with tools/sfx_capture.py
# and the guest as before it; saved for its plants, which run on the saved capture in
# seconds.
SFX_MILESTONE = m12-training-flight
SFX_TIMEOUT   = 10000
t-sfx-capture: host
	$(call RUN,sfx-capture,python3 tests/host_run.py --milestone m01-logo --sfx-capture --timeout $(SFX_TIMEOUT))
t-sab-sfx-capture:
	$(call RUN,sabotage-sfx-capture,python3 tests/host_run.py --sfx-plants)
# Host lockstep resume (tests/host_resume.py, docs/translator-design.md Resume): a
# flight milestone from its save at the flight's start (tmp/resume) when nothing that
# ran before the save changed, else from boot, saving anew. Its controls: changes to
# what ran before the save are refused and others are not (on the save, no host run);
# a resume with the handles' EMS mappings or an open file's position left out fails
# with a lockstep divergence (a timeout alone does not count): a planted run leaves
# the reference's path and need not reach the milestone, so it gets PLANT_TIMEOUT
# (seconds; an unplanted m12 resume runs in about 200).
RESUME_MILESTONE = m12-training-flight
RESUME_TIMEOUT   = 40000
PLANT_TIMEOUT    = 600
DIVERGED = ^(reference irq \#[0-9]+ .* not reached \(service events|service \#[0-9]+ |host: .*bytes differ|host: register |host: machine byte |frame: |EMS: guest read )
t-resume-%: host
	$(call RUN,resume-$*,python3 tests/host_run.py --milestone $* --bypass --resume --timeout $(RESUME_TIMEOUT))
t-resume-plants:
	$(call RUN,resume-plants,python3 tests/host_run.py --milestone $(RESUME_MILESTONE) --bypass --resume-plants)
t-sab-resume: host
	@mkdir -p tmp/test; for p in ems file; do \
		log=tmp/test/sabotage-resume-$$p.log; \
		if $(ENV) python3 tests/host_run.py --milestone $(RESUME_MILESTONE) --bypass --resume-plant $$p \
			--timeout $(PLANT_TIMEOUT) > $$log 2>&1; then echo "FAIL  plant $$p not caught ($$log)"; exit 1; \
		elif grep -q "^host run to .*: FAIL" $$log && grep -Eq '$(DIVERGED)' $$log; then \
			echo "ok    plant $$p caught: $$(grep -E '$(DIVERGED)' $$log | head -n 1)"; \
		else echo "FAIL  plant $$p: no lockstep divergence ($$log)"; tail -n 5 $$log; exit 1; fi; done

# The A1200 image (amiga/Makefile), copied from Secret Weapons of the Luftwaffe's.
# test-amiga (gate 5): the diagnostic replay image (tests/amiga_replay.py) replays
# the host reference's interrupts, REP slices, VGA status reads and clocks on the
# 68030 model; its capture at the milestone gets the host run's checks.
# AMIGA_ARGS: --screen (m03, m03c, m03p, m03q) or --bypass (later milestones);
# m10, m15 and m17 also --exempt with tests/host_run.py --bypass --exempt-out of the same
# milestone; a later milestone needs a longer --timeout (AMIGA_ARGS) than the default hour.
# test-amiga-live: the production image runs to the milestone label in real time
# (amiga/milestone.gdb.in); its state is timing-dependent, so it is not compared.
AMIGA_MILESTONE ?= m01-logo
AMIGA_CPU       ?= 68030
AMIGA_CAPTURE    = tmp/amiga-capture/$(AMIGA_MILESTONE)
amiga: gen-fresh
	@$(ENV) $(MAKE) -C amiga
amiga-sync: gen-fresh
	mkdir -p build/amiga-sync && ln -sf ../../amiga/Makefile build/amiga-sync/Makefile
	@$(ENV) $(MAKE) -C build/amiga-sync REPO=../.. SYNC=1
test-amiga: host
	$(ENV) AMIGA_CPU=$(AMIGA_CPU) python3 tests/amiga_replay.py --milestone $(AMIGA_MILESTONE) $(AMIGA_ARGS)
test-amiga-live: amiga
	@mkdir -p $(AMIGA_CAPTURE)
	sed -e "s|@LABEL@|$$(python3 tests/host_run.py --label --milestone $(AMIGA_MILESTONE))|" \
		-e "s|@OUT@|../$(AMIGA_CAPTURE)|" amiga/milestone.gdb.in > $(AMIGA_CAPTURE)/fixture.gdb
	$(ENV) cd amiga && AMIGA_CPU=$(AMIGA_CPU) ./debug.sh "" "../$(AMIGA_CAPTURE)/fixture.gdb" 2>&1 | \
		tee ../$(AMIGA_CAPTURE)/gdb.log
	grep -q '^XWING_MILESTONE_OK$$' $(AMIGA_CAPTURE)/gdb.log
# Music on Paula: the production image past the label (amiga/audio.gdb.in); key-on
# edges, re-hoster renders and Paula restarts must all be above 0, and the note timing
# (Audio.cpp, rt_opl_keyon_at): key-on restarts started on their CIA tick, at most 1
# late for 4 on it (ONSETS_CHECK; MEASURED on the title's music: 230 on it, 41 late, the
# late ones where the field task, which runs at a poll point, met the key-on past its
# tick, or a newer key-on came first). The title's music, 1500 fields: m01-logo's window
# holds 17 key-ons. t-sab-amiga-onsets: the image with every restart at the field
# (PLANT_ONSETS) must fail the note timing.
AUDIO_FIELDS ?= 1500
AUDIO_MILESTONE ?= m02-title
ONSETS_CHECK = awk '/^XWING_ONSETS /{split($$2,a,"=");split($$3,b,"=");ok=(a[2]>0&&b[2]*4<=a[2])} END{exit !ok}'
test-amiga-audio: AMIGA_MILESTONE = $(AUDIO_MILESTONE)
test-amiga-audio: amiga
	@mkdir -p $(AMIGA_CAPTURE)
	sed -e "s|@LABEL@|$$(python3 tests/host_run.py --label --milestone $(AMIGA_MILESTONE))|" \
		-e "s|@FIELDS@|$(AUDIO_FIELDS)|" amiga/audio.gdb.in > $(AMIGA_CAPTURE)/audio.gdb
	$(ENV) cd amiga && AMIGA_CPU=$(AMIGA_CPU) ./debug.sh "" "../$(AMIGA_CAPTURE)/audio.gdb" 2>&1 | \
		tee ../$(AMIGA_CAPTURE)/audio.log
	grep -Eq '^XWING_AUDIO fields=[0-9]+ irq0=[0-9]+ keyons=[1-9][0-9]* renders=[1-9][0-9]* restarts=[1-9][0-9]*$$' \
		$(AMIGA_CAPTURE)/audio.log
	$(ONSETS_CHECK) $(AMIGA_CAPTURE)/audio.log
t-sab-amiga-onsets: AMIGA_MILESTONE = $(AUDIO_MILESTONE)
t-sab-amiga-onsets: gen-fresh
	mkdir -p build/amiga-plant-onsets $(AMIGA_CAPTURE) && ln -sf ../../amiga/Makefile build/amiga-plant-onsets/Makefile
	@$(ENV) $(MAKE) -C build/amiga-plant-onsets REPO=../.. PLANT_ONSETS=1
	sed -e "s|@LABEL@|$$(python3 tests/host_run.py --label --milestone $(AMIGA_MILESTONE))|" \
		-e "s|@FIELDS@|$(AUDIO_FIELDS)|" amiga/audio.gdb.in > $(AMIGA_CAPTURE)/audio-plant.gdb
	$(ENV) cd amiga && AMIGA_CPU=$(AMIGA_CPU) XWING_ELF="$(CURDIR)/build/amiga-plant-onsets/out/XWing.elf" \
		./debug.sh "" "../$(AMIGA_CAPTURE)/audio-plant.gdb" "$(CURDIR)/build/amiga-plant-onsets/out/XWing.exe" 2>&1 | \
		tee ../$(AMIGA_CAPTURE)/audio-plant.log
	grep -q '^XWING_ONSETS ' $(AMIGA_CAPTURE)/audio-plant.log
	if $(ONSETS_CHECK) $(AMIGA_CAPTURE)/audio-plant.log; then echo "FAIL  plant onsets not caught"; exit 1; fi
	@echo "ok  plant onsets caught"
# Fades (amiga/fade.gdb.in): the first Enter's three fades to black, each present after
# a fade following a black palette on screen (runtime video.c, the DAC set while no rows
# are pending); FADE_CHECK: at least 3 such presents, none after a palette not black.
# t-sab-amiga-fade: the image without it (PLANT_FADE) must fail the check.
FADE_TO ?= 1470
FADE_CHECK = awk '/^XWING_FADE /{split($$2,a,"=");split($$3,b,"=");ok=(a[2]>=3&&b[2]==0)} END{exit !ok}'
test-amiga-fade: amiga
	@mkdir -p $(AMIGA_CAPTURE)
	sed -e "s|@TO@|$(FADE_TO)|" amiga/fade.gdb.in > $(AMIGA_CAPTURE)/fade.gdb
	$(ENV) cd amiga && AMIGA_CPU=$(AMIGA_CPU) XWING_ARGS="KEYS=1300:enter" ./debug.sh "" "../$(AMIGA_CAPTURE)/fade.gdb" 2>&1 | \
		tee ../$(AMIGA_CAPTURE)/fade.log
	$(FADE_CHECK) $(AMIGA_CAPTURE)/fade.log
t-sab-amiga-fade: gen-fresh
	mkdir -p build/amiga-plant-fade $(AMIGA_CAPTURE) && ln -sf ../../amiga/Makefile build/amiga-plant-fade/Makefile
	@$(ENV) $(MAKE) -C build/amiga-plant-fade REPO=../.. PLANT_FADE=1
	sed -e "s|@TO@|$(FADE_TO)|" amiga/fade.gdb.in > $(AMIGA_CAPTURE)/fade-plant.gdb
	$(ENV) cd amiga && AMIGA_CPU=$(AMIGA_CPU) XWING_ARGS="KEYS=1300:enter" \
		XWING_ELF="$(CURDIR)/build/amiga-plant-fade/out/XWing.elf" ./debug.sh "" "../$(AMIGA_CAPTURE)/fade-plant.gdb" \
		"$(CURDIR)/build/amiga-plant-fade/out/XWing.exe" 2>&1 | tee ../$(AMIGA_CAPTURE)/fade-plant.log
	grep -q '^XWING_FADE ' $(AMIGA_CAPTURE)/fade-plant.log
	if $(FADE_CHECK) $(AMIGA_CAPTURE)/fade-plant.log; then echo "FAIL  plant fade not caught"; exit 1; fi
	@echo "ok  plant fade caught"
# Speech on Paula (P10): the Sound Blaster build's production image on the Sound Blaster
# setup to the intro's end (amiga/speech.gdb.in), where real blocks must have started
# (more than CT-VOICE's one-byte interrupt test), then AUDIO_FIELDS more, in which more
# must end; any stop fails. Not the reference's count: on the 68030 the intro's pictures run
# behind its clock and its lines differ (MEASURED: 45 started by the label, the reference 44).
SPEECH_MILESTONE ?= m02i-intro-played
SPEECH_LIMIT ?= 60000
test-amiga-speech: export XWING_DRIVER = ADLIB_W.IMS
test-amiga-speech: AMIGA_MILESTONE = $(SPEECH_MILESTONE)
test-amiga-speech: amiga
	@mkdir -p $(AMIGA_CAPTURE)
	sed -e "s|@LABEL@|$$(python3 tests/host_run.py --label --milestone $(AMIGA_MILESTONE))|" \
		-e "s|@FIELDS@|$(AUDIO_FIELDS)|" -e "s|@LIMIT@|$(SPEECH_LIMIT)|" \
		amiga/speech.gdb.in > $(AMIGA_CAPTURE)/speech.gdb
	$(ENV) cd amiga && AMIGA_CPU=$(AMIGA_CPU) XWING_GAME_DIR=../tmp/dos/configured-sb/XWING \
		./debug.sh "" "../$(AMIGA_CAPTURE)/speech.gdb" 2>&1 | tee ../$(AMIGA_CAPTURE)/speech.log
	grep -Eq '^XWING_SPEECH_LABEL started=([2-9]|[1-9][0-9]+)$$' $(AMIGA_CAPTURE)/speech.log
	grep -Eq '^XWING_SPEECH fields=[0-9]+ started=[0-9]+ ended=([2-9]|[1-9][0-9]+) restarts=[1-9][0-9]*$$' \
		$(AMIGA_CAPTURE)/speech.log

# AdLib FM on Paula (P7): AmigaXDev's shared re-hoster (src/audio/fm_paula.c, vendored by
# amigaxdev.dosaudio, its options in src/platform/amiga/port_config.h) on the OPL logs of
# milestone runs (tools/reference.py --opl, named sound-<milestone>), checked against Nuked
# OPL from the DOSBox-X tree (tools/build_dosbox_x.sh) by AmigaXDev's tools/fm-check: each
# voice's level within 3 dB of the channels it plays on 95% of fields, its pitch within 10
# cents on 99%. The re-hoster's unit tests (render, phase, envelope, allocation, cache,
# quality) run in AmigaXDev's checks against the canonical code.
AUDIO_SRC = src/audio
AUDIO_CFG = src/platform/amiga
DOS_RUNTIME_TOOLS ?= $(HOME)/.local/share/amiga/dos-runtime/tools
FM_CHECK = $(DOS_RUNTIME_TOOLS)/fm-check -c $(AUDIO_CFG) -a $(AUDIO_SRC) -k $(NUKED)
audio-verify:
	PYTHONPATH=$(AMIGA_PYLIB) python3 -m amigaxdev.dosaudio verify .
DOSBOX_X_SRC ?= $(or $(XWING_DOSBOX_X_SRC),$(HOME)/.local/src/xwing-dosbox-x)
NUKED = $(DOSBOX_X_SRC)/src/hardware
FM_RUNS = m01-logo m02-title m06-concourse-pilot-saved m13-mission-flight
FM_OPL = ref/dosbox/runs/sound-$(1)/trace/opl.csv
build/tools/opl_render: tools/opl_render.cpp
	mkdir -p build/tools
	c++ -O2 -std=c++17 -I$(NUKED) -o $@ $< $(NUKED)/nukedopl.cpp
sound-reference: build/tools/opl_render
	python3 tools/reference.py --adlib --opl --jobs 2 --name sound $(FM_RUNS)
	mkdir -p tmp/sound
	for r in $(FM_RUNS); do build/tools/opl_render $(call FM_OPL,$$r) tmp/sound/$$r-fm.wav || exit 1; done
build/tools/fm_effect_check: tools/fm_effect_check.cpp $(AUDIO_SRC)/fm_paula.c $(AUDIO_SRC)/fm_paula.h $(AUDIO_CFG)/port_config.h
	@mkdir -p build/tools
	cc -O2 -std=c99 -Wall -Wextra -Werror -I$(AUDIO_CFG) -I$(AUDIO_SRC) -c -o build/tools/fm_effect_paula.o $(AUDIO_SRC)/fm_paula.c
	c++ -O2 -std=c++17 -I$(AUDIO_CFG) -I$(AUDIO_SRC) -I$(NUKED) -o $@ $< build/tools/fm_effect_paula.o $(NUKED)/nukedopl.cpp
# Prerendered effects against Nuked OPL on the original driver's captures
# (tools/sfx_capture.py from the m13 reference snapshot); WAVs in tmp/sound/sfx-wav.
tmp/sound/sfx-writes.csv: tools/sfx_capture.py
	python3 tools/sfx_capture.py
t-fm-effect: build/tools/fm_effect_check tmp/sound/sfx-writes.csv
	$(call RUN,fm-effect,mkdir -p tmp/sound/sfx-wav && build/tools/fm_effect_check tmp/sound/sfx-writes.csv tmp/sound/sfx-wav)
t-sab-fm-effect: build/tools/fm_effect_check tmp/sound/sfx-writes.csv
	$(call RUN,sabotage-fm-effect,mkdir -p tmp/test/sfx-wav && for s in pitch level end fade; do \
		! build/tools/fm_effect_check tmp/sound/sfx-writes.csv tmp/test/sfx-wav --sabotage $$s || exit 1; done)
# The prerender's assembly loop (fm_effect_run.s) on the 68020 core against the C loop.
t-fm-effect-asm: tmp/sound/sfx-writes.csv
	$(call RUN,fm-effect-asm,. amiga/env.sh && python3 tests/test_fm_effect_asm.py)
t-sab-fm-effect-asm: tmp/sound/sfx-writes.csv
	$(call RUN,sabotage-fm-effect-asm,. amiga/env.sh && python3 tests/test_fm_effect_asm.py --sabotage)
sound-fm:
	mkdir -p tmp/sound
	-for r in $(FM_RUNS); do $(FM_CHECK) $(call FM_OPL,$$r) tmp/sound/$$r-paula.wav; done
t-fm:
	$(call RUN,fm-paula,mkdir -p tmp/sound && for r in $(FM_RUNS); do \
		$(FM_CHECK) $(call FM_OPL,$$r) tmp/sound/$$r-paula.wav || exit 1; done)
t-sab-fm:
	$(call RUN,sabotage-fm-paula,mkdir -p tmp/test && for s in pitch level; do \
		! $(FM_CHECK) $(call FM_OPL,m06-concourse-pilot-saved) tmp/test/fm-sabotage.wav --sabotage $$s || exit 1; done)
# The effect player (src/platform/amiga/fx_play.c) on synthetic driver states.
t-fx-play:
	$(call RUN,fx-play,python3 tests/test_fx_play.py)
t-sab-fx-play:
	$(call RUN,sabotage-fx-play,python3 tests/test_fx_play.py --sabotage)
# The copper palette's incremental update (src/platform/amiga/palette_copper.c) against
# the full build, on synthetic DAC sequences.
t-palette-copper:
	$(call RUN,palette-copper,python3 tests/test_palette_copper.py)
t-sab-palette-copper:
	$(call RUN,sabotage-palette-copper,python3 tests/test_palette_copper.py --sabotage)
# The C2P straight from the guest's VGA window (src/platform/amiga/c2p_vga_030.s)
# against a model of the planar conversion, on the Unicorn 68020 core.
t-c2p-vga:
	$(call RUN,c2p-vga,python3 tests/test_c2p_vga.py)
t-sab-c2p-vga:
	$(call RUN,sabotage-c2p-vga,python3 tests/test_c2p_vga.py --sabotage)
# The Sound Blaster speech player (src/audio/sb_play.c, P10) on synthetic blocks.
t-sb-play:
	$(call RUN,sb-play,python3 tests/test_sb_play.py)
t-sab-sb-play:
	$(call RUN,sabotage-sb-play,python3 tests/test_sb_play.py --sabotage)
# The Chip cache of converted Sound Blaster blocks (src/platform/amiga/sb_cache.c) on
# synthetic guest bytes.
t-sb-cache:
	$(call RUN,sb-cache,python3 tests/test_sb_cache.py)
t-sab-sb-cache:
	$(call RUN,sabotage-sb-cache,python3 tests/test_sb_cache.py --sabotage)
# The read-ahead for the game's files (src/audio/file_buffer.c) against a
# memory file with dos.library's semantics.
t-file-buffer:
	$(call RUN,file-buffer,python3 tests/test_file_buffer.py)
t-sab-file-buffer:
	$(call RUN,sabotage-file-buffer,python3 tests/test_file_buffer.py --sabotage)
# The effects in flight on the 68030 model: the Amiga replay to m12 with the capture
# and prerender at the driver's init and the player running; no host check
# (tests/amiga_replay.py --sfx).
t-amiga-sfx: host
	$(ENV) AMIGA_CPU=$(AMIGA_CPU) python3 tests/amiga_replay.py --milestone $(SFX_MILESTONE) --screen --sfx
# Isolated audio changes: the sound checks and their plants.
gates-audio:
	@$(MAKE) -s -k -j$(JOBS) audio-verify t-fm t-sab-fm \
		t-fm-effect t-sab-fm-effect t-fm-effect-asm t-sab-fm-effect-asm t-fx-play t-sab-fx-play \
		t-sb-play t-sab-sb-play t-sb-cache t-sab-sb-cache

# Release (docs/release.md), copied from Secret Weapons of the Luftwaffe's Makefile and
# adapted. The release image is built in build/amiga-release with RELEASE=1 (no
# diagnostic arguments, amiga_platform.c) and stripped to amiga/out/XWing-release.exe:
# WHDLoad's LoadSeg of the symbol hunks never returns. The release is the Sound Blaster
# build (P10: speech; its installer writes the Sound Blaster configuration), so build/gen
# is regenerated for its driver when it holds the other one.
RELEASE_DRIVER = ADLIB_W.IMS
amiga-release release publish release-repro test-whdload test-release-workbench release-gen: export XWING_DRIVER = $(RELEASE_DRIVER)
release-gen:
	@$(ENV) python3 -m translator.check gen 2>/dev/null || { $(ENV) python3 -m translator.gen && $(ENV) python3 -m translator.check gen; }
amiga-release: release-gen
	mkdir -p build/amiga-release && ln -sf ../../amiga/Makefile build/amiga-release/Makefile
	@$(ENV) $(MAKE) -C build/amiga-release REPO=../.. RELEASE=1
	@$(ENV) elf2hunk build/amiga-release/out/XWing.elf amiga/out/XWing-release.exe -s
	python3 tools/hunk_relocs.py amiga/out/XWing-release.exe
	python3 tools/hunk_relocs.py --release-of build/amiga-release/out/XWing.exe amiga/out/XWing-release.exe
whdload:
	$(MAKE) -C whdload all test smoke boot-test load-test memfree
# tools/test_whdload.py: Kickstart 3.1 A1200 + RTB, WHDLoad, tmp/dos/configured-sb/XWING.
# The game needs more than 8 MB Fast RAM under WHDLoad: 16 MB Zorro III on the 68030.
# --analog: Custom1, the proportional joystick, found by the game.
test-whdload: whdload amiga-release
	@$(ENV) for m in smoke boot load run; do python3 tools/test_whdload.py --mode $$m --z3 16384 || exit 1; done
	@$(ENV) python3 tools/test_whdload.py --mode run --z3 16384 --analog
# The direct start: Installer installs the package (fresh, --keep replaces the drawer) and
# Workbench starts its X-Wing.info (default tool data/X-Wing) on the 68030 with 8 MiB Fast;
# the release image must reach the m01 label (amiga/workbench.gdb.in, debug.sh XWING_WORKBENCH).
RELEASE_INSTALLED = tmp/release-installed
# WORKBENCH_CPU: 68030 (the default), 68020 (the bare A1200), 68040 or 68060 (amiga/debug.sh).
WORKBENCH_CPU ?= 68030
WORKBENCH_FAST_KB ?= 8192
WORKBENCH_MILESTONE ?= m01-logo
test-release-workbench: amiga-release whdload install-data
	@mkdir -p $(RELEASE_INSTALLED)
	@$(ENV) python3 tools/test_release_installer.py fresh --keep $(RELEASE_INSTALLED)/X-Wing
	sed -e "s|@LABEL@|$$(python3 tests/host_run.py --label --milestone $(WORKBENCH_MILESTONE))|" amiga/workbench.gdb.in > $(RELEASE_INSTALLED)/workbench.gdb
	$(ENV) cd amiga && FSUAE_RUN=.run-workbench AMIGA_CPU=$(WORKBENCH_CPU) FAST_KB=$(WORKBENCH_FAST_KB) XWING_WORKBENCH=../$(RELEASE_INSTALLED)/X-Wing \
		XWING_ELF=../build/amiga-release/out/XWing.elf ./debug.sh "" ../$(RELEASE_INSTALLED)/workbench.gdb 2>&1 | \
		tee ../$(RELEASE_INSTALLED)/gdb.log
	grep -q '^XWING_WORKBENCH_OK$$' $(RELEASE_INSTALLED)/gdb.log
# Save and exit (gate 8): the non-release image saves the pilot LUKE at the concourse and
# leaves by the game's exit (tools/test_save_exit.py, amiga/save_exit.gdb).
test-save-exit: amiga
	@$(ENV) python3 tools/test_save_exit.py tmp/save-exit/$$(date +%Y%m%d-%H%M%S)
install-data:
	@$(ENV) $(MAKE) -C tools/install-data all amiga
# tools/install-data/test_install.py: the floppy images and the configured DOS install.
test-install-data:
	@$(ENV) $(MAKE) -C tools/install-data test
# Release from committed sources only; never a diagnostic build.
RELEASE_ARCHIVE = dist/X-Wing-$$(cat VERSION).lha
release:
	@git diff --quiet HEAD || { echo "release needs a clean tree: commit or stash first"; exit 1; }
	$(MAKE) amiga-release whdload install-data
	mkdir -p dist
	python3 tools/package_release.py amiga/out/XWing-release.exe dist
	python3 tools/check_release.py $(RELEASE_ARCHIVE)
	cd dist && shasum -a 256 X-Wing-$$(cat ../VERSION).lha > X-Wing-$$(cat ../VERSION).lha.sha256
release-check:
	python3 tools/check_release.py $(RELEASE_ARCHIVE)
# Publish the archive as GitHub release <version> (docs/release.md, "Publishing"): a dry
# run; PUBLISH=1 publishes. The build outputs are remade at HEAD and the archive must equal
# them, so the tag names a commit that builds it.
publish:
	@git diff --quiet HEAD || { echo "publish needs a clean tree: commit or stash first"; exit 1; }
	$(MAKE) amiga-release whdload install-data
	python3 tools/check_release.py $(RELEASE_ARCHIVE)
	cd dist && shasum -a 256 -c X-Wing-$$(cat ../VERSION).lha.sha256
	PUBLISH=$(PUBLISH) python3 tools/publish_release.py
# Reproducible: a second clean build in its own directory gives the same stripped image.
release-repro: amiga-release
	mkdir -p build/amiga-release-2 && ln -sf ../../amiga/Makefile build/amiga-release-2/Makefile
	@$(ENV) $(MAKE) -C build/amiga-release-2 REPO=../.. clean
	@$(ENV) $(MAKE) -C build/amiga-release-2 REPO=../.. RELEASE=1
	@$(ENV) elf2hunk build/amiga-release-2/out/XWing.elf build/amiga-release-2/out/XWing-release.exe -s
	python3 tools/hunk_relocs.py build/amiga-release-2/out/XWing-release.exe
	cmp amiga/out/XWing-release.exe build/amiga-release-2/out/XWing-release.exe
	@$(ENV) $(MAKE) -C build/amiga-release-2 REPO=../.. clean
