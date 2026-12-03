; Native compute row (annotations/hle.csv kind compute, resume continue; Secret
; Weapons of the Luftwaffe's docs/native-compute.md contract, tools/compute_oracle.py),
; on the generated state-block equates. Owner decision 2026-12-03 (docs/design.md,
; "P8 hand natives"): the music driver's waits after its OPL port writes.
;
; rt_hle_opl_wait: ADLIB_W.IMS+04BE2..+04BE6, +04BEC..+04BF0, +04C07..+04C0C and
; +04C12..+04C16, each to its continuation after the LOOP. The original loads CX
; from the delay its start calibrated ([442h] after the index port write, [444h]
; after the data port write), a NOP before the LOOP in one of them, and loops to
; itself until CX is 0: no write, no flag changed (MOV, NOP and LOOP leave them), CX
; 0 whatever the delay (0 wraps through 65,536 passes to 0). The OPL the runtime
; models needs no time between writes, so the native leaves CX 0 at once; the
; delay's read has no effect to keep, DS being below the video and EMS frames.
;
; Declined (d7 = 0) before any change: TF set; DS above 9000h.
;
; ABI (docs/native-compute.md): d0-d3 AX CX DX BX, d4/d5 SP/BP xor 7FFFh,
; a4/a5 SI/DI, a1/a2/a3 ES/SS/DS bases, a6 TOP (guest byte L at TOP - L);
; d6.l = CS at entry; d6, d7, a0 scratch.

	include	"equates.i"

	xdef	rt_hle_opl_wait

	section	.text,code

rt_hle_opl_wait:
	tst.b	G_TF(a6)
	bne.s	ow_no
	cmp.w	#$9000,G_DS(a6)
	bhi.s	ow_no
	clr.w	d1			; CX 0: the LOOP's end
	moveq	#1,d7
	rts
ow_no:	moveq	#0,d7
	rts
