; FRONTEND 335C:000E (annotations/hle.csv crawl_row). Sample a bitmap row
; at a 16.16 stride, painting the supplied colour only where the sample is
; nonzero. The effective stride includes LODSB's one-byte advance.

	include	"equates.i"
	xdef	rt_hle_crawl_row
	xref	smc_expose,smc_seg_limit

CR_PTR	equ	(LOADSEG+$3a07)*16+$5daa
CR_CODE	equ	(LOADSEG+$335c)*16
CR_ES	equ	0
CR_SI	equ	4
CR_WHOLE	equ	6
CR_DEST	equ	8
CR_SRC	equ	12
CR_SRC_END	equ	16
CR_COUNT	equ	20
CR_COLOUR	equ	22
CR_LOC	equ	24
CR_SAVED	equ	24		; d0-d3/a1/a3

; Half-open linear ranges may touch, but must not overlap.
CR_APART macro
	cmp.l	\2,\3
	bcc.s	.apart\@
	cmp.l	\4,\1
	bcs	cr_decline
.apart\@:
	endm

	section	.text,code
rt_hle_crawl_row:
	tst.b	G_DF(a6)
	bne	cr_no
	tst.b	G_TF(a6)
	bne	cr_no
	cmp.w	#$9001,G_DS(a6)
	bcc	cr_no
	move.w	G_DS(a6),d6
	cmp.w	smc_seg_limit,d6
	bcs	cr_no
	moveq	#0,d7
	move.w	d4,d7
	eori.w	#$7fff,d7
	cmp.w	#8,d7
	bcs	cr_no
	cmp.w	#$ffe8,d7
	bhi	cr_no
	movem.l	d0-d3/a1/a3,-(sp)
	lea	-CR_LOC(sp),sp
	lea	(a2,d4.w),a0		; TOP - SS:SP
	move.l	a6,d0
	sub.l	a0,d0
	cmp.l	#CR_CODE+$76,d0	; stack above the routine
	bcs	cr_decline
	cmp.l	#$9ffe8,d0
	bhi	cr_decline
	move.l	d0,d1
	subq.l	#8,d0
	add.l	#$18,d1
	move.l	#CR_PTR,d2
	move.l	#CR_PTR+4,d3
	CR_APART d0,d1,d2,d3
	moveq	#0,d1
	move.w	-$15(a0),d1		; number of output pixels
	beq	cr_decline		; CX=0 means a wrapping LOOPNE count
	cmp.w	#320,d1
	bhi	cr_decline
	move.w	d1,CR_COUNT(sp)
	move.b	-$16(a0),CR_COLOUR(sp)
	move.w	-$d(a0),d3		; integral part without LODSB
	move.w	d3,CR_WHOLE(sp)
	addq.w	#1,d3
	beq	cr_decline
	mulu.w	d1,d3
	move.w	-$f(a0),d2
	mulu.w	d1,d2
	clr.w	d2
	swap	d2
	add.l	d3,d2			; exact advance over the whole row
	moveq	#0,d0
	move.w	-$b(a0),d0
	mulu.w	#320,d0
	add.w	-9(a0),d0
	add.w	-5(a0),d0
	and.l	#$ffff,d0
	move.w	d0,CR_SI(sp)
	add.l	d0,d2
	cmp.l	#$10000,d2
	bhi	cr_decline		; early wrap is handled by the guest loop
	moveq	#0,d3
	move.w	-7(a0),d3
	cmp.w	smc_seg_limit,d3
	bcs	cr_decline
	lsl.l	#4,d3
	add.l	d3,d0
	add.l	d3,d2
	cmp.l	#$a0000,d2
	bhi	cr_decline
	move.l	d0,CR_SRC(sp)
	move.l	d2,CR_SRC_END(sp)
	move.l	a6,d3
	sub.l	a0,d3
	move.l	d3,d7
	subq.l	#8,d3
	add.l	#$18,d7
	CR_APART d0,d2,d3,d7
	lea	-CR_PTR(a6),a1
	moveq	#0,d0
	move.w	-$13(a0),d0
	mulu.w	#320,d0
	add.w	-$11(a0),d0
	add.w	-1(a1),d0
	and.l	#$ffff,d0
	add.l	d0,d1
	cmp.l	#$10000,d1
	bhi	cr_decline
	moveq	#0,d2
	move.w	-3(a1),d2
	move.w	d2,CR_ES(sp)
	lsl.l	#4,d2
	add.l	d2,d0
	add.l	d2,d1
	cmp.l	#$a0000,d1
	bhi	cr_decline
	CR_APART d0,d1,d3,d7		; destination apart from the stack
	move.l	CR_SRC(sp),d3
	move.l	CR_SRC_END(sp),d7
	CR_APART d0,d1,d3,d7		; and from the source
	move.l	#CR_CODE+$0e,d3
	move.l	#CR_CODE+$6e,d7
	CR_APART d0,d1,d3,d7		; and from the original instructions
	lea	-DRV_DS_SLOT(a6),a1
	moveq	#0,d3
	move.w	-1(a1),d3
	lsl.l	#4,d3
	move.l	d3,d7
	add.l	#$10000,d7
	CR_APART d0,d1,d3,d7		; IRQ0 driver's data (class G)

	move.l	d0,CR_DEST(sp)
	move.w	CR_ES(sp),G_ES(a6)
	lea	-$7fff(a6),a1
	suba.l	d2,a1
	move.w	CR_ES(sp),d6
	cmp.w	smc_seg_limit,d6
	bcc.s	.es_ready
	jsr	smc_expose
.es_ready:
	; DS is read only, and the destination is below VGA (vram-ds.csv).
	lea	(a2,d4.w),a0
	move.w	d5,d0
	eori.w	#$7fff,d0
	move.w	d0,1(a0)		; ENTER and the three pushes
	move.w	G_DS(a6),3(a0)
	move.w	a4,5(a0)
	move.w	a5,7(a0)
	move.w	CR_WHOLE(sp),-9(a0)	; source X slot reused for ADC's step
	moveq	#0,d2
	move.w	-$f(a0),d2
	swap	d2			; fractional step in the upper word
	movea.l	a6,a0
	suba.l	CR_SRC(sp),a0
	movea.l	a6,a3
	suba.l	CR_DEST(sp),a3
	addq.l	#1,a3
	moveq	#0,d0			; negative displacement from the source pointer
	moveq	#0,d3
	move.w	CR_WHOLE(sp),d3
	addq.l	#1,d3
	moveq	#0,d6			; fractional position, high word
	move.b	CR_COLOUR(sp),d7
	move.w	CR_COUNT(sp),d1
	subq.w	#2,d1
	bmi.s	.last
.pixel:
	tst.b	(a0,d0.l)
	beq.s	.transparent
	move.b	d7,-(a3)
	bra.s	.advance
.transparent:
	subq.l	#1,a3
.advance:
	add.l	d2,d6
	subx.l	d3,d0
	dbra	d1,.pixel
.last:
	moveq	#2,d1			; transparent RETF at +7FBBD
	tst.b	(a0,d0.l)
	beq.s	.flags
	move.b	d7,-(a3)
	moveq	#1,d1			; painted RETF at +7FBAF
.flags:
	neg.w	d0
	add.w	CR_SI(sp),d0
	addq.w	#1,d0			; the final LODSB's SI, before the ADC
	move.w	d0,d7
	subq.w	#1,d3			; integer step without LODSB
	add.l	d2,d6			; final fractional addition supplies X
	ori.b	#4,ccr			; ADDX computes Z for this word alone
	addx.w	d3,d0
	move.w	ccr,G_FL(a6)
	move.b	d0,G_PF(a6)
	eor.b	d3,d7
	eor.b	d0,d7
	move.b	d7,G_AF(a6)
	swap	d6
	move.w	d6,d2			; DX holds the fractional remainder
	move.l	d1,d7
	moveq	#0,d1			; LOOPNE consumed the full row
	moveq	#0,d0
	move.b	CR_COLOUR(sp),d0
	lsl.w	#8,d0
	cmp.b	#1,d7
	bne.s	.done
	move.b	CR_COLOUR(sp),d0
.done:
	move.l	CR_LOC+12(sp),d3
	movea.l	CR_LOC+20(sp),a3
	lea	CR_LOC+CR_SAVED(sp),sp
	rts

cr_decline:
	lea	CR_LOC(sp),sp
	movem.l	(sp)+,d0-d3/a1/a3
cr_no:
	moveq	#0,d7
	rts
