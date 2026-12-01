; The C2P bench's variant 1 (tools/c2p_bench.py): Kalms' c2p1x1_8_c5_030_2 through
; AmigaXDev's rectangle adapter (kalms-c2p/README.md), unchanged, for the 320x200 chunky
; frame and the non-interleaved bitmaps: a source row every 320 bytes, a destination row
; every 40 bytes in a plane, 8000 bytes a plane.
C2P_SOURCE_STRIDE equ 320
C2P_OUTPUT_STRIDE equ 40
C2P_PLANE_STRIDE  equ 8000
C2P_MAX_WIDTH     equ 320
        include "KalmsC2PRect.s"
