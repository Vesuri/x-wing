; Native compute row (annotations/hle.csv kind compute, resume continue; Secret
; Weapons of the Luftwaffe's docs/native-compute.md contract, tools/compute_oracle.py),
; on the generated state-block equates. Owner decision 2026-12-03 (docs/design.md,
; "P8 hand natives"): FLIGHT's proximity test with its distance estimate.
;
; rt_hle_proximity: FLIGHT.OVL+06D44, the routine at +06D3C after its frame (PUSH BP,
; SUB SP,1Ah, PUSH DI, PUSH SI), to its endpoints: +06D81 (SUB AX,AX: no contact,
; the routine's return of 0) and the exit +06FBB (contact: the event code that
; follows stays generated).
;
; The routine, with BP its frame and [BP+8] an object's index: [D5E6] = 0, [D5E8] =
; 4; three 32-bit position differences ([D3C0] - [D56C], [D3C8] - [D59C], [D562] -
; [D5A4]) to [BP-18h], [BP-14h], [BP-8], each made absolute in place and refused
; (to +06D81) when its high word is above 4 (signed) or 4 with a low word other than
; 0; then the distance estimate +08988 (called: the largest of three unsigned
; dwords plus a quarter of the other two, its own order of ties) of the three to
; [BP-10h] and [D5E6], refused likewise. Then six more absolute differences sum to
; the three locals ([BP-4] the last), BX = [BP+8] * 54h to [BP-1Ah], DI = 12h times
; the object's type byte [BX+9810h], ES = [65BE], [BP-0Ch] the dword ES:[DI+469h]
; (zero-extended), shifted left 2 (types 10h and 0Dh, the helper XWING.EXE
; 0141:24DA) or right 4 (class [BX+980Fh] 6 or 5, 0141:24F8, arithmetic) through
; DS:[BP-0Ch]; the estimate of the three locals plus it, and contact when that is
; not below [BP-10h] (unsigned).
;
; Here: the same reads and writes, the registers and flags the original leaves at
; each endpoint, and the words its calls leave below SP: the estimate's six
; argument words, CS, its return IP and BP (the second estimate's overwrite the
; first's and the shift helper's, all of them). The working values in registers:
; the differences and sums 32-bit in data registers, CS in a4, the first estimate
; and its quarter in a1 and a5, the second's in a1 and a4; BX with the object's
; type and class in d0, ES with DI in d5, from the checks; BP from the frame
; pointer; the table word read where it is used; no memory temporaries.
;
; Declined (d7 = 0) before any write: TF set; DS above 9000h or below CS + 1000h;
; SS other than DS (the shift helpers write [BP-0Ch] through DS); SP other than BP -
; 1Eh, BP below 30h or above FFF6h; the window SS:[BP-30h, BP) (the locals and the
; calls' words) meeting a DS variable the routine reads or writes, or the object's
; two bytes; those bytes meeting [D5E6..D5E9]; the table word ES:[DI+469h] (ES =
; [65BE]) past 9FFFFh (so no ES in the video or EMS frames) or meeting the window or
; [D5E6..D5E9].
;
; ABI (docs/native-compute.md): d0-d3 AX CX DX BX, d4/d5 SP/BP xor 7FFFh,
; a4/a5 SI/DI, a1/a2/a3 ES/SS/DS bases, a6 TOP (guest byte L at TOP - L);
; d6.l = CS at entry; d6, d7, a0 scratch.

	include	"equates.i"

	xdef	rt_hle_proximity

PX_MISS		equ	1		; +06D81: SUB AX,AX
PX_HIT		equ	2		; +06FBB: the contact's code
RET_EST1	equ	$0ac2		; +06E02: after the first estimate's CALL
RET_EST2	equ	$0c66		; +06FA6: after the second's
PX_VARS_END	equ	$d5ea		; the end of the highest variable, [D5E6..D5E9]

; a DS dword (low word at offset \1) into \2
DSL	macro
	move.w	($7ffe-(\1+2),a3),\2
	swap	\2
	move.w	($7ffe-\1,a3),\2
	endm

; a frame dword: the local at BP-\1 (its high word at BP-\1+2), a0 = the frame
LST	macro
	move.w	\2,(\1,a0)
	swap	\2
	move.w	\2,(\1-2,a0)
	swap	\2
	endm
LLD	macro
	move.w	(\1-2,a0),\2
	swap	\2
	move.w	(\1,a0),\2
	endm

; |[\1] - [\2]| to the local at BP-\3; d6 = the difference before its sign (AX, DX)
ABSD	macro
	DSL	\1,d6
	DSL	\2,d7
	sub.l	d7,d6
	move.l	d6,d7
	bpl.s	.p\@
	neg.l	d7
.p\@:	LST	\3,d7
	endm

	section	.text,code

rt_hle_proximity:
	tst.b	G_TF(a6)
	bne	px_no
	moveq	#0,d7
	move.w	G_DS(a6),d7
	cmp.w	#$9000,d7
	bhi	px_no
	cmp.w	G_SS(a6),d7
	bne	px_no
	sub.l	d6,d7
	cmp.l	#$1000,d7
	blt	px_no
	movem.l	d0-d5/a1/a4/a5,-(sp)
	movea.l	d6,a4			; CS, for the estimates' words
	moveq	#0,d0
	move.w	d5,d0
	eor.w	#$7fff,d0		; BP
	moveq	#0,d1
	move.w	d4,d1
	eor.w	#$7fff,d1		; SP
	move.l	d0,d7
	sub.l	d1,d7
	cmp.l	#$1e,d7
	bne	px_decline
	cmp.l	#$30,d0
	bcs	px_decline
	cmp.l	#$fff6,d0
	bhi	px_decline
	lea	(-1,a2,d5.w),a0		; the frame: the word at BP-k is (k,a0)
	move.l	d0,d1
	sub.l	#$30,d1			; the window [d1, d0)
	cmp.l	#PX_VARS_END,d1		; above every variable: none meets it
	bcc.s	.obj
	lea	px_vars,a1
.v:	move.w	(a1)+,d2		; a variable's offset
	beq.s	.obj
	moveq	#0,d3
	move.w	d2,d3
	cmp.l	d0,d3
	bcc.s	.v			; at or above BP
	add.l	#4,d3
	cmp.l	d1,d3
	bls.s	.v			; ends at or below the window
	bra	px_decline
.obj:	moveq	#0,d2
	move.w	(-8,a0),d2		; [BP+8]: the index
	mulu.w	#$54,d2			; BX: its low word
	move.w	d2,d3
	add.w	#$980f,d3
	bsr	px_objbyte		; d7 the class
	bne	px_decline
	swap	d2
	move.b	d7,d2			; d2: BX in the high word, the class in the low byte
	addq.w	#1,d3
	bsr	px_objbyte		; d7 the type
	bne	px_decline
	andi.w	#$ff,d7
	lsl.w	#8,d7
	move.b	d2,d7
	move.w	d7,d2
	movea.l	d2,a5			; kept: BX, the type, the class
	lsr.w	#8,d7
	moveq	#0,d2
	move.b	d7,d2
	mulu.w	#$12,d2			; DI = 12h * the type
	moveq	#0,d3
	move.w	($7ffe-$65be,a3),d3	; ES = [65BE]
	move.l	d3,d7
	swap	d7
	move.w	d2,d7
	movea.l	d7,a1			; kept: ES in the high word, DI in the low
	lsl.l	#4,d3
	add.w	#$469,d2		; DI + 469h (16 bits)
	add.l	d2,d3			; the table word's linear address
	move.l	d3,d2
	addq.l	#2,d2
	cmp.l	#$a0000,d2
	bhi	px_decline
	moveq	#0,d4
	move.w	G_DS(a6),d4
	lsl.l	#4,d4			; DS * 16
	move.l	d4,d5
	add.l	d1,d5			; the window's linear start
	move.l	d4,d6
	add.l	d0,d6			; its end
	cmp.l	d6,d3
	bcc.s	.t1
	cmp.l	d5,d2
	bhi	px_decline
.t1:	move.l	d4,d5
	add.l	#$d5e6,d5
	move.l	d5,d6
	addq.l	#4,d6
	cmp.l	d6,d3
	bcc.s	.t2
	cmp.l	d5,d2
	bhi	px_decline
.t2:	; the checks' values to the routine: d0 BX, the type and the class (as a5),
	; d5 ES and DI (as a1); the table word is read where it is used (no write of the
	; routine meets it: checked above)
	move.l	a5,d0
	move.l	a1,d5

	; -- every check passed: the original's writes from here
	clr.w	($7ffe-$d5e6,a3)	; [D5E6] = 0
	move.w	#4,($7ffe-$d5e8,a3)	; [D5E8] = 4
	ABSD	$d3c0,$d56c,$18		; x
	bsr	px_limit
	bne	px_miss_ax
	ABSD	$d3c8,$d59c,$14		; y
	bsr	px_limit
	bne	px_miss_ax
	ABSD	$d562,$d5a4,$08		; z
	bsr	px_limit
	bne	px_miss_ax

	; the first estimate's words below SP: z, y, x (high first), CS, IP, BP
	LLD	$18,d1			; x
	LLD	$14,d2			; y
	LLD	$08,d3			; z
	move.w	#RET_EST1,d6
	bsr	px_estwords
	bsr	px_dist			; d6 the estimate, d7 the quarter it added second
	LST	$10,d6			; [BP-10h]
	move.w	d6,($7ffe-$d5e6,a3)
	swap	d6
	move.w	d6,($7ffe-$d5e8,a3)
	swap	d6
	movea.l	d6,a1			; the estimate
	movea.l	d7,a5			; its quarter
	; CMP DX,4; JL on; JLE: OR AX,AX; JE on; else no contact
	swap	d6
	cmp.w	#4,d6
	blt.s	.stage2
	bgt.s	.miss4
	swap	d6
	tst.w	d6
	beq.s	.stage2
	move.w	ccr,d7			; OR AX,AX: CF OF 0, ZF SF; AF undefined
	move.b	d7,G_FL+1(a6)
	move.b	d6,G_PF(a6)
	bra	px_miss_rq
.miss4:	move.w	d6,d7
	moveq	#4,d6
	bsr	px_cmpf			; CMP DX,4
	bra	px_miss_rq

.stage2:
	ABSD	$d3c0,$cfec,$18
	ABSD	$d3c8,$cff8,$14
	ABSD	$d562,$d004,$08
	ABSD	$d56c,$d010,$04
	LLD	$04,d1
	LLD	$18,d2
	add.l	d1,d2
	LST	$18,d2			; [BP-18h] += [BP-4]
	ABSD	$d59c,$d1ae,$04
	LLD	$04,d1
	LLD	$14,d2
	add.l	d1,d2
	LST	$14,d2
	ABSD	$d5a4,$d3b8,$04
	LLD	$04,d1
	LLD	$08,d2
	add.l	d1,d2
	LST	$08,d2
	move.l	d0,d3
	swap	d3
	move.w	d3,($1a,a0)		; [BP-1Ah] = BX
	moveq	#0,d1			; the size: the table word ES:[DI+469h]
	move.w	d5,d1
	add.w	#$469,d1		; DI + 469h (16 bits)
	move.l	d5,d2
	clr.w	d2
	lsr.l	#8,d2
	lsr.l	#4,d2			; ES * 16
	add.l	d2,d1			; its linear address
	movea.l	a6,a5
	suba.l	d1,a5			; guest byte L at TOP - L
	moveq	#0,d1
	move.b	(-1,a5),d1		; high byte at L + 1
	lsl.w	#8,d1
	move.b	(a5),d1			; low byte at L: the size, zero-extended
	move.w	d0,d6
	lsr.w	#8,d6			; the type
	cmp.b	#$10,d6
	beq.s	.shl
	cmp.b	#$0d,d6
	beq.s	.shl
	cmp.b	#6,d0			; the class
	beq.s	.sar
	cmp.b	#5,d0
	bne.s	.size
.sar:	asr.l	#4,d1			; 0141:24F8, through DS:[BP-0Ch]
	bra.s	.size
.shl:	lsl.l	#2,d1			; 0141:24DA
	; (the helpers' words below SP: the second estimate's overwrite them all)
.size:	LST	$0c,d1			; [BP-0Ch], [BP-0Ah]
	; the second estimate: the three locals plus the size
	LLD	$18,d2
	add.l	d1,d2
	LLD	$14,d3
	add.l	d1,d3
	LLD	$08,d4
	add.l	d1,d4
	move.l	d2,d1			; a
	move.l	d3,d2			; b
	move.l	d4,d3			; c
	move.w	#RET_EST2,d6
	bsr	px_estwords
	bsr	px_dist			; d6 the estimate, d7 its quarter
	; CMP DX,[BP-0Eh]; JA contact; JB none; CMP AX,[BP-10h]; JAE contact; else none
	move.l	a1,d1			; the first estimate
	move.l	d6,d2
	movea.l	d6,a1			; the second, AX DX
	movea.l	d7,a4			; its quarter, CX BX (CS no longer needed)
	swap	d1
	swap	d2
	cmp.w	d1,d2
	bne.s	.cmp
	swap	d1
	swap	d2
.cmp:	move.w	d2,d7
	move.w	d1,d6
	bsr	px_cmpf
	cmp.w	d1,d2
	scc	d0			; not below: contact (the high words differ: above)
	moveq	#PX_MISS,d7
	tst.b	d0
	beq.s	.out
	moveq	#PX_HIT,d7
	; the registers: AX DX the estimate, CX BX its quarter, SI [BP+8], DI, ES; the
	; entry's high words kept
.out:	movea.w	d5,a5			; DI
	swap	d5
	move.w	d5,G_ES(a6)		; ES
	andi.l	#$ffff,d5
	lsl.l	#4,d5
	movem.l	(sp)+,d0-d3
	move.l	a1,d6
	move.w	d6,d0			; AX
	swap	d6
	move.w	d6,d2			; DX
	move.l	a4,d6
	move.w	d6,d1			; CX
	swap	d6
	move.w	d6,d3			; BX
	movea.w	(-8,a0),a4		; SI = [BP+8]
	lea	-$7fff(a6),a1
	suba.l	d5,a1			; ES's base
	movem.l	(sp)+,d4/d5		; SP, BP as they came
	lea	12(sp),sp		; a1, a4, a5: set above
	rts

; no contact in stage 1: AX DX the difference (d6), the rest as at the entry
px_miss_ax:
	movem.l	(sp)+,d0-d5/a1/a4/a5
	move.w	d6,d0			; AX
	swap	d6
	move.w	d6,d2			; DX
	moveq	#PX_MISS,d7
	rts

; no contact after the first estimate: AX DX it, CX BX its quarter
px_miss_rq:
	move.l	a1,d6
	move.l	a5,d7
	movem.l	(sp)+,d0-d5/a1/a4/a5
	move.w	d6,d0
	swap	d6
	move.w	d6,d2
	move.w	d7,d1
	swap	d7
	move.w	d7,d3
	moveq	#PX_MISS,d7
	rts

px_decline:
	movem.l	(sp)+,d0-d5/a1/a4/a5
px_no:	moveq	#0,d7
	rts

; px_limit: the local just stored (d7, absolute) against 4.0: CMP hi,4; JL on; JG
; refused; CMP lo,0; JE on (JNE refused). Z set: on; else refused with the flags of
; the compare that refused it. d6 kept.
px_limit:
	move.l	d6,-(sp)
	move.l	d7,d6
	swap	d6
	cmp.w	#4,d6
	blt.s	.on
	bgt.s	.hi
	tst.w	d7
	beq.s	.on
	moveq	#0,d6			; CMP lo,0
	bsr	px_cmpf
	bra.s	.off
.hi:	move.w	d6,d7
	moveq	#4,d6
	bsr	px_cmpf			; CMP hi,4
.off:	move.l	(sp)+,d6
	moveq	#1,d7
	rts
.on:	move.l	(sp)+,d6
	moveq	#0,d7
	rts

; px_cmpf: the x86 CMP a,b (a - b) flags into the state block: a in d7.w, b in d6.w
; (CF OF ZF SF from the CCR, PF from the result's low byte, AF its bit 4); d6, d7
; clobbered
px_cmpf:
	movem.l	d0/d1,-(sp)
	move.w	d7,d0
	sub.w	d6,d0
	move.w	ccr,d1
	move.b	d1,G_FL+1(a6)
	move.b	d0,G_PF(a6)
	eor.w	d7,d6
	eor.w	d0,d6
	move.b	d6,G_AF(a6)
	movem.l	(sp)+,d0/d1
	rts

; px_estwords: an estimate's words below SP (SP-2 down to SP-18: BP-20h to BP-30h):
; c high, c low, b high, b low, a high, a low (a, b, c in d1, d2, d3), CS (a4),
; its return IP (d6.w), BP (from the frame pointer); d7 clobbered
px_estwords:
	swap	d3
	move.w	d3,($20,a0)
	swap	d3
	move.w	d3,($22,a0)
	swap	d2
	move.w	d2,($24,a0)
	swap	d2
	move.w	d2,($26,a0)
	swap	d1
	move.w	d1,($28,a0)
	swap	d1
	move.w	d1,($2a,a0)
	move.w	a4,($2c,a0)
	move.w	d6,($2e,a0)
	move.l	a0,d7			; a0 = SS's base + (BP xor 7FFFh) - 1
	sub.l	a2,d7
	addq.l	#1,d7
	eor.w	#$7fff,d7
	move.w	d7,($30,a0)		; BP
	rts

; px_dist: +08988 of a, b, c (d1, d2, d3, unsigned): d6 the estimate, d7 the quarter
; its CX:BX hold (BX the high word)
px_dist:
	cmp.l	d1,d2
	bcc.s	.ge			; b >= a
	cmp.l	d1,d3
	bcc.s	.ge			; c >= a
	move.l	d3,d6			; a the largest: c/4 + b/4 + a
	lsr.l	#2,d6
	move.l	d2,d7
	lsr.l	#2,d7
	add.l	d7,d6
	add.l	d1,d6
	rts
.ge:	cmp.l	d1,d2
	bls.s	.c			; b <= a
	cmp.l	d2,d3
	bcc.s	.c			; c >= b
	move.l	d3,d6			; b the largest: c/4 + a/4 + b
	lsr.l	#2,d6
	move.l	d1,d7
	lsr.l	#2,d7
	add.l	d7,d6
	add.l	d2,d6
	rts
.c:	move.l	d2,d6			; else: b/4 + a/4 + c
	lsr.l	#2,d6
	move.l	d1,d7
	lsr.l	#2,d7
	add.l	d7,d6
	add.l	d3,d6
	rts

; px_objbyte: the DS byte at offset d3.w into d7 (Z clear and d7 undefined when it
; meets the window [d1, d0) or [D5E6..D5E9]); d3 kept
px_objbyte:
	moveq	#0,d7
	move.w	d3,d7
	cmp.l	d0,d7
	bcc.s	.w
	cmp.l	d1,d7
	bcc.s	.bad
.w:	cmp.l	#$d5e6,d7
	bcs.s	.ok
	cmp.l	#$d5ea,d7
	bcs.s	.bad
.ok:	move.w	d3,d7
	eor.w	#$7fff,d7
	move.b	(0,a3,d7.w),d7
	cmp.b	d7,d7			; Z set
	rts
.bad:	moveq	#1,d7			; Z clear
	rts

	section	.data,data
	even
; the DS variables the routine reads or writes (4 bytes each but [65BE])
px_vars:
	dc.w	$65bc,$cfec,$cff8,$d004,$d010,$d1ae,$d3b8,$d3c0,$d3c8
	dc.w	$d562,$d56c,$d59c,$d5a4,$d5e6,0
