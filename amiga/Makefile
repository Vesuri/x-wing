# X-Wing — Amiga cross-build (m68k-amiga-elf-gcc), A1200 68020/AGA.
# Copied from Secret Weapons of the Luftwaffe's (manifest/references.tsv) and adapted.
#
#   . ./env.sh && make   — build out/XWing.exe (SYNC=1: the sync image)
#   make clean           — remove obj/ and out/
#   ./run.sh             — boot in FS-UAE (A1200, Kickstart 3.1)
#   ./debug.sh [ROM] [fixture.gdb] — source-level debug via the FS-UAE GDB stub
#
# Code lives under $(REPO)/src; this directory holds only build infrastructure.

OUT      = out/XWing
CC       = m68k-amiga-elf-gcc
AS       = m68k-amiga-elf-as
VASM     = vasmm68k_mot
OBJDUMP  = m68k-amiga-elf-objdump
PYTHON   = python3
SDKDIR   = $(abspath $(dir $(shell which $(CC)))../m68k-amiga-elf/sys-include)
SUPPORT  = $(abspath $(dir $(shell which $(CC)))../../support)
REPO      = ..
AMIGA_PYLIB ?= $(HOME)/.local/share/amiga/pylib
AMIGA_SRC = $(REPO)/src/platform/amiga
FRAMEWORK = $(AMIGA_SRC)/framework
RUNTIME   = $(REPO)/src/runtime
AUDIO     = $(REPO)/src/audio
GEN       = $(REPO)/build/gen

CCFLAGS  = -g -MP -MMD -m68020 -msoft-float -O2 -nostdlib \
	-fomit-frame-pointer -fno-tree-loop-distribution \
	-ffunction-sections -fdata-sections -Wall -Wextra -Werror \
	-Wno-volatile-register-var
CPPFLAGS = $(CCFLAGS) -fno-rtti -fno-exceptions -fno-use-cxa-atexit -fcheck-new \
	-std=gnu++17 -fpermissive -Wno-write-strings -Wno-pointer-arith \
	-Wno-ignored-qualifiers -Wno-sign-compare \
	-Wno-parentheses -Wno-unused-parameter \
	-include "$(FRAMEWORK)/SASCCompat.h" \
	-I"$(FRAMEWORK)" -I"$(FRAMEWORK)/compat-include" -I"$(AMIGA_SRC)" -I"$(AUDIO)" -I"$(RUNTIME)"
ASFLAGS  = -mcpu=68020 -g --register-prefix-optional -I"$(SDKDIR)"
VASMFLAGS = -m68020 -Felf -quiet -x -no-opt -nowarn=62 -I"$(SDKDIR)" -Iobj
# Generated code: vasm picks branch sizes (translator/emit.py output, never edited);
# tools/assemble_gen.py adds -m68020 -Felf -quiet -x -nowarn=62 to these.
VASMGEN  =
LDFLAGS  = -Wl,--emit-relocs,--gc-sections,-Ttext=0,-Map=$(OUT).map

# start.o first: DOS enters the first hunk at offset 0, and the link check below
# holds _start there.
OBJECTS = obj/start.o obj/main.o obj/XWing.o obj/Input.o obj/Audio.o obj/GCCRuntime.o \
	obj/framework_amiga_hardware.o obj/framework_bitmap.o \
	obj/framework_copper_list.o obj/framework_palette24.o obj/palette_copper.o \
	obj/gcc8_c_support.o obj/gcc8_a_support.o obj/memory.o obj/version.o \
	obj/amiga_platform.o obj/fm_paula.o obj/paula_out.o obj/fx_play.o obj/sb_play.o obj/sb_cache.o obj/file_buffer.o obj/fm_effect_run.o obj/amiga_run.o obj/c2p_vga_030.o obj/rt_entry.o obj/compute_screen.o obj/compute_palette.o obj/compute_sprite.o obj/compute_crawl.o obj/compute_spans.o obj/compute_walk.o obj/compute_sprite_row.o obj/compute_vertex.o obj/compute_edges.o obj/compute_coverage.o obj/compute_stars.o obj/compute_opl.o obj/compute_proximity.o obj/compute_objscan.o obj/compute_getc.o obj/compute_chunk.o \
	$(patsubst $(RUNTIME)/%.c,obj/rt_%.o,$(wildcard $(RUNTIME)/*.c)) obj/program.o

# Sync image (Secret Weapons of the Luftwaffe's docs/irq-plan.md I8): the
# generated sync-point checks and the runtime's sync mode (no tick at the CIA
# interrupt, keys as IRQ1), for make amiga-sync and every replay image.
# Production has neither.
ifneq ($(SYNC)$(REPLAY),)
CCFLAGS += -DXWING_SYNC
VASMGEN += -DXWING_SYNC=1
VASMFLAGS += -DXWING_SYNC=1
else
VASMFLAGS += -DXWING_DAC_BATCH=1
endif

# The note timing's plant (make t-sab-amiga-onsets): every key-on restart at the field
# again (Audio.cpp), built in its own directory.
ifneq ($(PLANT_ONSETS),)
CCFLAGS += -DXWING_PLANT_FIELD_ONSETS
endif
# The fades' plant (make t-sab-amiga-fade): no DAC shown with a frame held back (video.c).
ifneq ($(PLANT_FADE),)
CCFLAGS += -DXWING_PLANT_FADE
endif

# Intro timing observer, built in its own directory by tools/intro_amiga.py.
ifneq ($(INTRO_TIMING),)
CCFLAGS += -DXWING_INTRO_TIMING -I"$(REPO)/tools/intro-timing" -I"$(INTRO_TIMING)"
ifneq ($(INTRO_CUTS),)
CCFLAGS += -DXWING_INTRO_CUTS
INTRO_CUT_HEADER = $(INTRO_TIMING)/intro_cuts.h
endif
ifneq ($(INTRO_SPRITE_CENSUS),)
CCFLAGS += -DXWING_INTRO_SPRITE_CENSUS
VASMFLAGS += -DXWING_INTRO_SPRITE_CENSUS=1 -I"$(INTRO_TIMING)"
obj/compute_sprite.o: $(INTRO_TIMING)/intro_sprite.i
INTRO_SPRITE_HEADER = $(INTRO_TIMING)/intro_sprite.h
endif
OBJECTS += obj/intro_observer.o obj/intro_hook.o
obj/intro_observer.o: $(REPO)/tools/intro-timing/observer.c $(INTRO_TIMING)/intro_shots.h $(INTRO_CUT_HEADER) $(INTRO_SPRITE_HEADER) | obj
	$(CC) $(CCFLAGS) -ffreestanding -I"$(RUNTIME)" -I"$(AMIGA_SRC)" -c -o $@ $<
obj/intro_hook.o: $(REPO)/tools/intro-timing/hook.s | obj
	$(VASM) $(VASMFLAGS) -o $@ $<
endif

# The Sound Blaster build (P10, translator/image.py's default driver ADLIB_W.IMS; owner,
# 2026-11-27: the AdLib setup is no longer supported):
# the speech player's Chip blocks (Audio.cpp, sb_play.c, sb_cache.c).
# Both builds share obj/: the objects the flag changes depend on the
# driver's stamp, which a switch replaces.
# Its production image compiles in every generated poll point (XWING_SYNC in the
# generated code gates only the poll checks, translator/emit.py poll): IRQ 7
# reaches CT-VOICE's handler at the reference's own delivery points, not only at
# irq-polls.csv's (MEASURED: with those alone, the intro's first voice's IRQ 7
# was taken 1414 fields after its post). The runtime stays the production one.
XWING_DRIVER ?= ADLIB_W.IMS
ifeq ($(XWING_DRIVER),ADLIB_W.IMS)
CCFLAGS += -DXWING_SB
ifeq ($(SYNC)$(REPLAY),)
VASMGEN += -DXWING_SYNC=1
endif
DRIVER_STAMP = obj/driver-sb.stamp
else
DRIVER_STAMP = obj/driver-adlib.stamp
endif

# Diagnostic replay image (tests/amiga_replay.py), built in its own working
# directory from the reference's recorded inputs in $(REPLAY); never a release.
ifneq ($(REPLAY),)
CCFLAGS += -DXWING_REPLAY -I"$(REPLAY)"
VASMFLAGS += -DXWING_REPLAY=1
# --screen: the copy-protection hook declines, so the translated screen runs
ifneq ($(REPLAY_SCREEN),)
VASMFLAGS += -DXWING_REPLAY_SCREEN=1
endif
OBJECTS += obj/replay_c.o obj/replay_s.o
obj/replay_c.o: $(REPO)/tests/amiga_replay.c $(REPLAY)/replay_data.h | obj
	$(CC) $(CCFLAGS) -ffreestanding -I"$(RUNTIME)" -c -o $@ $<
obj/replay_s.o: $(REPO)/tests/amiga_replay.s replay_options.i | obj
	$(VASM) $(VASMFLAGS) -I. -o $@ $<
endif

# Release image: no diagnostic arguments or tool types (amiga_platform.c).
# The source-annotated listing out/XWing.s only on request (LISTING=1): nothing
# reads it, and objdump -S takes minutes on every link.
LISTING ?=
ifneq ($(RELEASE),)
ifneq ($(INTRO_TIMING),)
$(error Intro timing is a diagnostic build)
endif
CCFLAGS += -DXWING_RELEASE
LISTING =
endif

.DEFAULT_GOAL := all
.PHONY: all clean verify-runtime c2p-bench
# Never leave a truncated executable that looks up to date after elf2hunk fails.
.DELETE_ON_ERROR:

all: $(OUT).exe

obj out:
	mkdir -p $@

verify-runtime: obj/gcc8_c_support.o
	PYTHONPATH='$(AMIGA_PYLIB)' $(PYTHON) -m amigaxdev.dos.verify_amiga_runtime $(OBJDUMP) $<

obj/start.o: $(AMIGA_SRC)/start.c | obj
	$(CC) $(CCFLAGS) -ffreestanding -c -o $@ $<

obj/main.o: $(REPO)/src/main.cpp | obj
	$(CC) $(CPPFLAGS) -c -o $@ $<

obj/XWing.o: $(AMIGA_SRC)/XWing.cpp | obj
	$(CC) $(CPPFLAGS) -c -o $@ $<

$(DRIVER_STAMP): | obj
	rm -f obj/driver-*.stamp
	touch $@

obj/Audio.o: $(AMIGA_SRC)/Audio.cpp $(DRIVER_STAMP) | obj
	$(CC) $(CPPFLAGS) -c -o $@ $<

obj/Input.o: $(AMIGA_SRC)/Input.cpp | obj
	$(CC) $(CPPFLAGS) -c -o $@ $<

obj/GCCRuntime.o: $(AMIGA_SRC)/GCCRuntime.cpp | obj
	$(CC) $(CPPFLAGS) -c -o $@ $<

obj/framework_amiga_hardware.o: $(FRAMEWORK)/AmigaHardware.cpp | obj
	$(CC) $(CPPFLAGS) -c -o $@ $<

obj/framework_bitmap.o: $(FRAMEWORK)/Bitmap.cpp | obj
	$(CC) $(CPPFLAGS) -c -o $@ $<

obj/framework_copper_list.o: $(FRAMEWORK)/CopperList.cpp | obj
	$(CC) $(CPPFLAGS) -c -o $@ $<

obj/framework_palette24.o: $(FRAMEWORK)/Palette24Bit.cpp | obj
	$(CC) $(CPPFLAGS) -c -o $@ $<

obj/gcc8_c_support.o: $(SUPPORT)/gcc8_c_support.c Makefile | obj
	# Runtime implementations must not be folded into calls to themselves.
	# Its _start loses main's result and the Workbench message: start.c's runs.
	$(CC) $(CCFLAGS) -fno-builtin -Dmemcpy=xwing_support_memcpy -Dmemset=xwing_support_memset \
		-D_start=xwing_unused_shared_start -c -o $@ $<

obj/gcc8_a_support.o: $(SUPPORT)/gcc8_a_support.s | obj
	$(AS) $(ASFLAGS) -o $@ $<

obj/memory.o: $(AMIGA_SRC)/memory.s | obj
	$(VASM) $(VASMFLAGS) -o $@ $<

obj/amiga_platform.o: $(AMIGA_SRC)/amiga_platform.c $(DRIVER_STAMP) | obj
	$(CC) $(CCFLAGS) -ffreestanding -I"$(RUNTIME)" -I"$(AMIGA_SRC)" -I"$(AUDIO)" -c -o $@ $<

# AmigaXDev's shared audio (src/audio/, vendored: amigaxdev.dosaudio), its options in
# port_config.h and port_entry.i.
AUDIO_CC = $(CC) $(CCFLAGS) -ffreestanding -I"$(AMIGA_SRC)" -I"$(AUDIO)"
obj/fm_paula.o: $(AUDIO)/fm_paula.c $(AUDIO)/fm_paula.h $(AMIGA_SRC)/port_config.h | obj
	$(AUDIO_CC) -DFM_EFFECT_ASM -c -o $@ $<
obj/paula_out.o: $(AUDIO)/paula_out.c $(AUDIO)/paula_out.h $(AUDIO)/fm_paula.h $(AMIGA_SRC)/port_config.h | obj
	$(AUDIO_CC) -c -o $@ $<

obj/fx_play.o: $(AMIGA_SRC)/fx_play.c $(AMIGA_SRC)/fx_play.h $(AUDIO)/fm_paula.h | obj
	$(AUDIO_CC) -c -o $@ $<
obj/palette_copper.o: $(AMIGA_SRC)/palette_copper.c | obj
	$(CC) $(CCFLAGS) -ffreestanding -c -o $@ $<
obj/sb_play.o: $(AUDIO)/sb_play.c $(AUDIO)/sb_play.h $(AUDIO)/fm_paula.h $(AMIGA_SRC)/port_config.h | obj
	$(AUDIO_CC) -c -o $@ $<
obj/sb_cache.o: $(AMIGA_SRC)/sb_cache.c $(AMIGA_SRC)/sb_cache.h | obj
	$(AUDIO_CC) -c -o $@ $<
obj/file_buffer.o: $(AUDIO)/file_buffer.c $(AUDIO)/file_buffer.h $(AMIGA_SRC)/port_config.h | obj
	$(AUDIO_CC) -c -o $@ $<

obj/fm_effect_run.o: $(AUDIO)/fm_effect_run.s $(AMIGA_SRC)/port_entry.i | obj
	$(VASM) $(VASMFLAGS) -I"$(AMIGA_SRC)" -o $@ $<

obj/amiga_run.o: $(AMIGA_SRC)/amiga_run.s | obj
	$(VASM) $(VASMFLAGS) -o $@ $<

obj/c2p_vga_030.o: $(AMIGA_SRC)/c2p_vga_030.s | obj
	$(VASM) $(VASMFLAGS) -o $@ $<

obj/rt_%.o: $(RUNTIME)/%.c | obj
	$(CC) $(CCFLAGS) -ffreestanding -I"$(RUNTIME)" -c -o $@ $<

obj/rt_entry.o: $(RUNTIME)/rt_entry.s | obj
	$(VASM) $(VASMFLAGS) -I"$(RUNTIME)" -o $@ $<

# the native compute rows (annotations/hle.csv kind compute) on the generated equates
obj/compute_%.o: $(RUNTIME)/compute_%.s $(GEN)/equates.i | obj
	$(VASM) $(VASMFLAGS) -I"$(GEN)" -o $@ $<

# each generated file its own unit, an unchanged one from build/asm-cache (tools/assemble_gen.py)
obj/program.o: $(GEN)/program.s $(wildcard $(GEN)/*.s) $(REPO)/tools/assemble_gen.py $(DRIVER_STAMP) | obj
	VASM=$(VASM) $(PYTHON) $(REPO)/tools/assemble_gen.py $(GEN) $@ $(VASMGEN)

obj/version.o: $(AMIGA_SRC)/version.s | obj
	$(AS) $(ASFLAGS) -o $@ $<

$(OUT).elf: $(OBJECTS) | out verify-runtime
	$(CC) $(CCFLAGS) $(LDFLAGS) $(OBJECTS) -o $@
	@test "$$($(OBJDUMP) -t $@ | awk '$$NF == "_start" && $$4 == ".text" { print $$1 }')" = 00000000 || \
		{ echo "_start is not at the hunk start" >&2; rm -f $@; exit 1; }
	@# A restart's DMA-off window (paula_out.c, between its two plat_paula_dma calls) is
	@# plat_paula_wait's VHPOSR poll (a non-volatile poll compiled to nothing: 0.91 on a 68040),
	@# and plat_paula_dma writes DMACON.
	@$(OBJDUMP) -d -C --no-show-raw-insn $@ | awk '/<plat_paula_wait>:/ { f = 1; next } \
		/<plat_paula_dma>:/ { g = 1; next } /^$$/ { f = g = 0 } f && /dff006/ { w++ } g && /dff096/ { d = 1 } \
		END { exit !(w >= 2 && d) }' || \
		{ echo "plat_paula_wait: no VHPOSR poll, or plat_paula_dma no DMACON write" >&2; rm -f $@; exit 1; }
	$(if $(LISTING),$(OBJDUMP) --disassemble --no-show-raw-ins -S $@ > $(OUT).s 2>/dev/null || true)

# Kickstart 3.1's LoadSeg reads at most 65535 offsets per RELOC32 block (tools/hunk_relocs.py).
$(OUT).exe: $(OUT).elf
	elf2hunk $< $@
	$(PYTHON) $(REPO)/tools/hunk_relocs.py $@

# The C2P bench (tools/c2p_bench.py, docs/perf-method.md): the display's conversion
# alone, its variants against the recorded film workload. Its baselines: the routine
# before the C2P read the VGA window (git show 0605741) and Kalms' kernel through
# AmigaXDev's adapter (kalms-c2p, unchanged).
KALMS_C2P ?= $(HOME)/.local/share/amiga/kalms-c2p
NDK_I     ?= $(HOME)/.local/share/amiga/ndk/Include_I
BENCH_BASE = 0605741
BENCH_OBJ = obj/start.o obj/bench_c2p.o obj/bench_copy.o obj/bench_c2p_bm.o obj/bench_kalms_rect.o \
	obj/c2p_vga_030.o obj/GCCRuntime.o obj/framework_amiga_hardware.o obj/framework_bitmap.o \
	obj/framework_copper_list.o obj/gcc8_c_support.o obj/gcc8_a_support.o obj/memory.o

c2p-bench: out/c2p_bench.exe

out/c2p_bench.elf: $(BENCH_OBJ) | out
	$(CC) $(CCFLAGS) -Wl,--emit-relocs,--gc-sections,-Ttext=0 $(BENCH_OBJ) -o $@
	@test "$$($(OBJDUMP) -t $@ | awk '$$NF == "_start" && $$4 == ".text" { print $$1 }')" = 00000000 || \
		{ echo "_start is not at the hunk start" >&2; rm -f $@; exit 1; }

out/c2p_bench.exe: out/c2p_bench.elf
	elf2hunk $< $@

obj/bench_c2p.o: $(REPO)/tools/c2p-bench/c2p_bench.cpp | obj
	$(CC) $(CPPFLAGS) -c -o $@ $<

obj/bench_copy.o: $(REPO)/tools/c2p-bench/bench_copy.c | obj
	$(CC) $(CCFLAGS) -ffreestanding -c -o $@ $<

obj/bench_c2p_bm.s: | obj
	git -C $(REPO) show $(BENCH_BASE):src/platform/amiga/c2p1x1_8_c5_bm.s > $@

obj/bench_c2p_bm.o: obj/bench_c2p_bm.s
	$(VASM) $(VASMFLAGS) -o $@ $<

obj/bench_kalms_rect.o: $(REPO)/tools/c2p-bench/kalms_rect.s $(KALMS_C2P)/KalmsC2PRect.s | obj
	$(VASM) $(VASMFLAGS) -I"$(KALMS_C2P)" -I"$(NDK_I)" -o $@ $<

clean:
	$(RM) -r obj out

-include obj/*.d

