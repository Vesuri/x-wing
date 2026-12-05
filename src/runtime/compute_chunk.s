; Native compute row (annotations/hle.csv kind compute, resume continue; Secret
; Weapons of the Luftwaffe's docs/native-compute.md contract, tools/compute_oracle.py),
; on the generated state-block equates. Owner decision 2026-12-05 (docs/design.md,
; "P8 hand natives"): the copy loop of FLIGHT's resource reader, the flight start's
; hold on the hyperspace frame.
;
; rt_hle_chunk_copy: FLIGHT.OVL+188A2 to +188C3, inside the resource reader at
; +18856 (1CC8:0486), which reads its block 40h bytes at a time with the C library's
; fread into a buffer on its stack at SS:[BP-48h] and copies each chunk to the far
; destination [BP+0Ah]:[BP+8] + [BP-8]; the continuation +188C6 (SUB [BP+0Ch],DI).
;
; The loop, DI the chunk's bytes (not 0: +1889E skips it): SI = [BP-8]; [BP-4] = DI;
; DI = [BP-2]; CX = [BP-4]; ES = [BP+0Ah]; then per byte AL = SS:[BP+DI-48h]; BX =
; [BP+8]; ES:[BX+SI] = AL; INC SI; INC DI; CMP DI,CX; JB; then [BP-8] = SI; DI =
; [BP-4].
;
; Here: the bytes from [BP-2] to the chunk's count copied at once; the same writes
; ([BP-4], [BP-8] and the destination), the registers as the original leaves them
; (AL the last byte, BX [BP+8], CX the count, SI past the last byte, ES [BP+0Ah];
; DI the count as at the entry, [BP-4] set from it, so a5 is not written) and the flags of the last CMP, DI = CX: ZF and PF set, CF, SF, OF and AF
; clear.
;
; Declined (d7 = 0) before any write: TF set; BP below 48h or above FFF3h (the frame
; SS:[BP-48h, BP+0Ch) wrapping); [BP-2] not below the count, or the count above 40h
; (the source would leave the buffer SS:[BP-48h, BP-8)); the destination wrapping its
; segment; ES below 32D4h, or above 9000h and below D001h (the generated store's plain
; path, no code, cells or screen, or its EMS path: from D001h the destination through
; the EMS guard, rt_ems_es, once for the run); the destination meeting the frame
; SS:[BP-48h, BP+0Ch) (the buffer, [BP-8], [BP-4], [BP-2], [BP+8] and [BP+0Ah]), or
; the music driver's DOS memory block (from DRVSEG, its MCB's size; no valid MCB:
; declined): the IRQ0 footprint's class G, the row's excludes, whose handler accesses
; stay in that block (owner decision 2026-11-28).
;
; ABI (docs/native-compute.md): d0-d3 AX CX DX BX, d4/d5 SP/BP xor 7FFFh,
; a4/a5 SI/DI, a1/a2/a3 ES/SS/DS bases, a6 TOP (guest byte L at TOP - L);
; d6.l = CS at entry; d6, d7, a0 scratch.

	include	"equates.i"

	xdef	rt_hle_chunk_copy
	xref	rt_ems_es

CC_CONTINUE	equ	1		; +188C6: the row's continuation
CC_BUFFER	equ	$48		; the chunk buffer at SS:[BP-48h]
CC_CHUNK	equ	$40		; its bytes
CC_ES_LO	equ	$32d4		; the generated store's plain path: ES from here
CC_ES_HI	equ	$9000		; to here
CC_ES_EMS	equ	$d001		; from here through the EMS guard

	section	.text,code

rt_hle_chunk_copy:
	tst.b	G_TF(a6)
	bne	cc_no
	movem.l	d0-d5/a4,-(sp)
	moveq	#0,d0
	move.w	d5,d0
	eor.w	#$7fff,d0		; BP
	cmp.l	#CC_BUFFER,d0
	bcs	cc_decline
	cmp.l	#$fff3,d0
	bhi	cc_decline
	move.w	d0,cc_bp
	lea	(-1,a2,d5.w),a0		; the frame: the word at BP-k is (k,a0), at BP+k (-k,a0)
	moveq	#0,d1
	move.w	a5,d1			; the count, DI
	moveq	#0,d2
	move.w	(2,a0),d2		; [BP-2]: the first byte
	cmp.l	d1,d2
	bcc	cc_decline		; not below the count
	cmp.l	#CC_CHUNK,d1
	bhi	cc_decline		; past the buffer
	move.w	d1,cc_n
	move.w	d2,cc_first
	move.l	d1,d3
	sub.l	d2,d3			; k, the bytes to copy (1..40h)
	moveq	#0,d7
	move.w	(-8,a0),d7		; BX = [BP+8]
	move.w	d7,cc_bx
	moveq	#0,d5
	move.w	(8,a0),d5		; SI = [BP-8]
	move.w	d5,cc_si
	add.l	d7,d5
	and.l	#$ffff,d5		; BX + SI, 16 bits
	move.w	d5,cc_off
	move.l	d5,d7
	add.l	d3,d7
	cmp.l	#$10000,d7
	bhi	cc_decline		; the destination wraps
	moveq	#0,d6
	move.w	(-$a,a0),d6		; ES = [BP+0Ah]
	cmp.w	#CC_ES_LO,d6
	bcs	cc_decline
	cmp.w	#CC_ES_HI,d6
	bls.s	.es
	cmp.w	#CC_ES_EMS,d6
	bcs	cc_decline		; the screen's windows and the rest below the frame's
.es:	move.w	d6,cc_es
	lsl.l	#4,d6
	add.l	d6,d5			; the destination's linear start
	move.l	d5,d7
	add.l	d3,d7			; and end
	; the frame SS:[BP-48h, BP+0Ch), linear
	moveq	#0,d6
	move.w	G_SS(a6),d6
	lsl.l	#4,d6
	add.l	d0,d6
	move.l	d6,d4
	sub.l	#CC_BUFFER,d4		; its start
	add.l	#$c,d6			; its end
	cmp.l	d6,d5
	bcc.s	.apart			; the destination starts at or past its end
	cmp.l	d4,d7
	bhi	cc_decline		; and ends past its start: they meet
.apart:	; the destination [d5, d7) against the driver's block (class G, owner decision
	; 2026-11-28): its MCB at DRVSEG - 1
	movea.l	a6,a0
	suba.l	#(DRVSEG-1)*16,a0
	cmp.b	#'M',(a0)
	beq.s	.mcb
	cmp.b	#'Z',(a0)
	bne	cc_decline
.mcb:	moveq	#0,d6
	move.w	-4(a0),d6		; the block's paragraphs (the MCB's word at 3)
	lsl.l	#4,d6
	add.l	#DRVSEG*16,d6		; its end
	cmp.l	d6,d5
	bcc.s	.g			; the destination starts at or past its end
	cmp.l	#DRVSEG*16,d7
	bhi	cc_decline		; and ends past its start: they meet

.g:	; -- every check passed: the original's writes from here. [BP-4] = the count
	lea	(-1,a2),a0
	move.w	cc_bp,d6
	eor.w	#$7fff,d6
	lea	(0,a0,d6.w),a0		; the frame again: the word at BP-k is (k,a0)
	move.w	cc_n,(4,a0)
	; the copy: k bytes, guest byte L at TOP - L, so up the guest's addresses is down
	; the host's. The source: SS:[BP-48h + first]
	moveq	#0,d6
	move.w	cc_first,d6
	add.l	#-CC_BUFFER,d6
	neg.l	d6			; 48h - first: the source's first byte is at BP minus it
	lea	(2,a0,d6.l),a0		; past its first byte (at 1 + d6), for the predecrement
	movea.l	a6,a1
	suba.l	d5,a1
	addq.l	#1,a1			; past the destination's first byte
	cmpi.w	#CC_ES_EMS,cc_es
	bcs.s	.plain
	move.w	cc_es,G_ES(a6)		; in the EMS frame: the guard, once for the run
	moveq	#0,d7
	move.w	cc_es,d7
	lsl.l	#4,d7
	lea	-$7fff(a6),a1
	suba.l	d7,a1			; the plain base: the guard's when the frame is live
	moveq	#0,d7
	move.w	cc_off,d7
	move.l	d3,d6
	movem.l	d3/a0,-(sp)
	jsr	rt_ems_es		; a1: the base for these bytes
	movem.l	(sp)+,d3/a0
	move.l	#$8000,d7
	moveq	#0,d6
	move.w	cc_off,d6
	sub.l	d6,d7
	adda.l	d7,a1			; past ES:[BX+SI], for the predecrement
.plain:
	move.l	d3,d7
	subq.l	#1,d7			; k - 1 (below 40h)
.copy:	move.b	-(a0),d6
	move.b	d6,-(a1)
	dbra	d7,.copy
	moveq	#0,d6
	move.b	(a1),d6			; the last byte stored: AL
	move.b	d6,cc_al
	; [BP-8] = SI + k
	lea	(-1,a2),a0
	move.w	cc_bp,d7
	eor.w	#$7fff,d7
	lea	(0,a0,d7.w),a0
	move.w	cc_si,d7
	add.w	d3,d7
	move.w	d7,(8,a0)
	move.w	d7,cc_si
	movem.l	(sp)+,d0-d5/a4
	move.b	cc_al,d0		; AL
	move.w	cc_n,d1			; CX
	move.w	cc_bx,d3		; BX
	movea.w	cc_si,a4		; SI
	moveq	#0,d6
	move.w	cc_es,d6
	move.w	d6,G_ES(a6)
	lsl.l	#4,d6
	lea	-$7fff(a6),a1
	suba.l	d6,a1			; ES's base
	; CMP DI,CX with DI = CX: ZF, PF (the result byte 0); CF SF OF AF clear
	move.b	#$04,G_FL+1(a6)
	clr.b	G_PF(a6)
	clr.b	G_AF(a6)
	moveq	#CC_CONTINUE,d7
	rts

cc_decline:
	movem.l	(sp)+,d0-d5/a4
cc_no:	moveq	#0,d7
	rts

	section	.bss,bss
	even
cc_bp:		ds.w	1
cc_n:		ds.w	1
cc_first:	ds.w	1
cc_bx:		ds.w	1
cc_si:		ds.w	1
cc_off:		ds.w	1
cc_es:		ds.w	1
cc_al:		ds.b	1
