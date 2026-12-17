; Native compute rows (annotations/hle.csv kind compute, resume continue; Secret
; Weapons of the Luftwaffe's docs/native-compute.md contract, tools/compute_oracle.py),
; on the generated state-block equates. Owner decision 2026-12-05 (docs/design.md,
; "P8 hand natives"): the copy loops of FLIGHT's two chunk readers, also used by
; FRONTEND's resource reader during the intro's scene cuts.
;
; Each reader reads its block 40h bytes at a time with the C library's fread into a
; buffer on its stack and copies each chunk to a far destination plus a running offset:
; rt_hle_chunk_copy, FLIGHT.OVL+188A2 to +188C3 in the resource reader +18856 (the
; buffer SS:[BP-48h], the destination [BP+0Ah]:[BP+8] + [BP-8]; the continuation +188C6,
; SUB [BP+0Ch],DI), and rt_hle_chunk_copy_4a, +03FE2 to +04003 in the reader +03F8E
; (the buffer SS:[BP-4Ah], the destination [BP+8]:[BP+6] + [BP-0Ah]; the continuation
; +04006, SUB [BP-6],DI). FRONTEND's +11B51 uses +188A2's layout and continues
; at +11B75. The loop, with the buffer at BP-B, BX's word at BP+X, ES's at
; BP+E and SI's at BP-S, DI the chunk's bytes (not 0: the JE before skips it):
; SI = [BP-S]; [BP-4] = DI; DI = [BP-2]; CX = [BP-4]; ES = [BP+E]; then per byte
; AL = SS:[BP+DI-B]; BX = [BP+X]; ES:[BX+SI] = AL; INC SI; INC DI; CMP DI,CX; JB;
; then [BP-S] = SI; DI = [BP-4].
;
; Here: the bytes from [BP-2] to the chunk's count copied at once; the same writes
; ([BP-4], [BP-S] and the destination), the registers as the original leaves them
; (AL the last byte, BX [BP+X], CX the count, SI past the last byte, ES [BP+E];
; DI the count as at the entry, [BP-4] set from it, so a5 is not written) and the
; flags of the last CMP, DI = CX: ZF and PF set, CF, SF, OF and AF clear.
;
; Declined (d7 = 0) before any write: TF set; BP below B or the frame SS:[BP-B,
; BP+end) wrapping; [BP-2] not below the count, or the count above 40h (the source
; would leave the buffer); the destination wrapping its segment; ES below 32D4h, or
; above 9000h and below D001h (the generated store's plain path, no code, cells or
; screen, or its EMS path: from D001h the destination through the EMS guard,
; rt_ems_es, once for the run); the destination meeting the frame (the buffer, the
; locals and the destination's words), or the music driver's DOS memory block (from
; DRVSEG, its MCB's size; no valid MCB: declined): the IRQ0 footprint's class G, the
; rows' excludes, whose handler accesses stay in that block (owner decision
; 2026-11-28).
;
; ABI (docs/native-compute.md): d0-d3 AX CX DX BX, d4/d5 SP/BP xor 7FFFh,
; a4/a5 SI/DI, a1/a2/a3 ES/SS/DS bases, a6 TOP (guest byte L at TOP - L);
; d6.l = CS at entry; d6, d7, a0 scratch.

	include	"equates.i"

	xdef	rt_hle_chunk_copy
	xdef	rt_hle_chunk_copy_4a
	xref	rt_ems_es

CC_CONTINUE	equ	1		; the row's continuation (+188C6, +04006, +11B75)
CC_CHUNK	equ	$40		; its bytes
CC_ES_LO	equ	$32d4		; the generated store's plain path: ES from here
CC_ES_HI	equ	$9000		; to here
CC_ES_EMS	equ	$d001		; from here through the EMS guard

	section	.text,code

; CHUNK entry, buffer, BX, ES, SI, end: the loop on the frame of its reader, the
; buffer SS:[BP-buffer], BX = [BP+BX], ES = [BP+ES], SI = [BP-SI], the frame
; SS:[BP-buffer, BP+end)
CHUNK	macro
\1:
	tst.b	G_TF(a6)
	bne	cc_no
	movem.l	d0-d5/a1/a4,-(sp)		; the outputs go into these slots, then all come back
	moveq	#0,d0
	move.w	d5,d0
	eor.w	#$7fff,d0		; d0 BP
	cmp.l	#\2,d0
	bcs	cc_decline
	cmp.l	#$ffff-\6,d0
	bhi	cc_decline
	lea	(-1,a2,d5.w),a0		; a0 the frame for the run: the word at BP-k (k,a0), BP+k (-k,a0)
	moveq	#0,d1
	move.w	a5,d1			; d1 the count, DI
	moveq	#0,d2
	move.w	(2,a0),d2		; d2 [BP-2], the first byte
	cmp.l	d1,d2
	bcc	cc_decline		; not below the count
	cmp.l	#CC_CHUNK,d1
	bhi	cc_decline		; past the buffer
	move.l	d1,d3
	sub.l	d2,d3			; d3 k, the bytes to copy (1..40h)
	moveq	#0,d4
	move.w	(-\3,a0),d4		; d4 BX = [BP+\3]
	moveq	#0,d5
	move.w	(\5,a0),d5		; d5 SI = [BP-\5]
	move.l	d4,d6
	add.w	d5,d6			; d6 BX + SI, 16 bits: the destination's offset
	move.l	d6,d7
	add.l	d3,d7
	cmp.l	#$10000,d7
	bhi	cc_decline		; the destination wraps
	moveq	#0,d7
	move.w	(-\4,a0),d7		; ES = [BP+\4]
	cmp.w	#CC_ES_LO,d7
	bcs	cc_decline
	cmp.w	#CC_ES_HI,d7
	bls.s	.es
	cmp.w	#CC_ES_EMS,d7
	bcs	cc_decline		; the screen's windows and the rest below the frame's
.es:	movea.l	d7,a4			; a4 ES
	lsl.l	#4,d7
	add.l	d6,d7			; d7 the destination's linear start
	; the frame SS:[BP-\2, BP+\6), linear, against the destination [d7, d7 + k)
	movea.l	d0,a1
	moveq	#0,d0
	move.w	G_SS(a6),d0
	lsl.l	#4,d0
	add.l	a1,d0			; d0 SS:BP, linear
	movea.l	d0,a1
	adda.w	#\6,a1			; its end
	cmpa.l	d7,a1
	bls.s	.apart			; the destination starts at or past its end
	movea.l	d7,a1
	adda.l	d3,a1			; the destination's end
	sub.l	#\2,d0			; the frame's start
	cmpa.l	d0,a1
	bhi	cc_decline		; past it: they meet
.apart:	; against the driver's block (class G, owner decision 2026-11-28): its MCB at
	; DRVSEG - 1
	movea.l	a6,a1
	suba.l	#(DRVSEG-1)*16,a1
	cmp.b	#'M',(a1)
	beq.s	.mcb
	cmp.b	#'Z',(a1)
	bne	cc_decline
.mcb:	moveq	#0,d0
	move.w	-4(a1),d0		; the block's paragraphs (the MCB's word at 3)
	lsl.l	#4,d0
	add.l	#DRVSEG*16,d0		; its end
	cmp.l	d0,d7
	bcc.s	.g			; the destination starts at or past its end
	move.l	d7,d0
	add.l	d3,d0
	cmp.l	#DRVSEG*16,d0
	bhi	cc_decline		; and ends past its start: they meet

.g:	; -- every check passed: the original's writes from here
	move.w	d1,(4,a0)		; [BP-4] = the count
	add.w	d3,d5			; SI past the last byte
	move.w	d5,(\5,a0)		; [BP-\5] = SI
	; the copy: guest byte L at TOP - L, so up the guest's addresses is down the host's
	; for both; a0 past the source's first byte SS:[BP-\2 + first]
	lea	(2+\2,a0),a0
	suba.l	d2,a0
	move.l	d6,d2			; d2 the destination's offset (first no longer needed)
	move.w	a4,d0
	cmp.w	#CC_ES_EMS,d0
	bcc.s	.ems
	movea.l	a6,a1
	suba.l	d7,a1
	addq.l	#1,a1			; past the destination's first byte
	bra.s	.copy
.ems:	move.w	a4,G_ES(a6)		; in the EMS frame: the guard, once for the run
	move.l	a4,d7
	lsl.l	#4,d7
	lea	-$7fff(a6),a1
	suba.l	d7,a1			; the plain base: the guard's when the frame is live
	move.l	d6,d7			; the offset
	move.l	d3,d6			; the bytes
	jsr	rt_ems_es		; a1: the base for these bytes (d6, d7 changed)
	move.l	#$8000,d7
	sub.l	d2,d7
	adda.l	d7,a1			; past ES:[BX+SI], for the predecrement
.copy:	move.w	d3,d7
	lsr.w	#2,d7
	beq.s	.tail
	subq.w	#1,d7
.long:	move.l	-(a0),-(a1)		; four bytes, the same order on both sides
	dbra	d7,.long
.tail:	move.w	d3,d7
	and.w	#3,d7
	beq.s	.done
	subq.w	#1,d7
.byte:	move.b	-(a0),-(a1)
	dbra	d7,.byte
.done:	; the outputs into the saved slots: AL the last byte stored, CX the count, BX,
	; SI (as movea.w would); DX, the high bytes and DI as they were
	move.b	(a1),3(sp)		; AL
	move.w	d1,6(sp)		; CX
	move.w	d4,14(sp)		; BX
	ext.l	d5
	move.l	d5,28(sp)		; SI
	move.l	a4,d7
	movem.l	(sp)+,d0-d5/a1/a4
	move.w	d7,G_ES(a6)
	lsl.l	#4,d7
	lea	-$7fff(a6),a1
	suba.l	d7,a1			; ES's base
	; CMP DI,CX with DI = CX: ZF, PF (the result byte 0); CF SF OF AF clear
	move.b	#$04,G_FL+1(a6)
	clr.b	G_PF(a6)
	clr.b	G_AF(a6)
	moveq	#CC_CONTINUE,d7
	rts
	endm

	CHUNK	rt_hle_chunk_copy,$48,8,$a,8,$c
	CHUNK	rt_hle_chunk_copy_4a,$4a,6,8,$a,$a

cc_decline:
	movem.l	(sp)+,d0-d5/a1/a4
cc_no:	moveq	#0,d7
	rts
