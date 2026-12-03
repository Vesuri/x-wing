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
; first's and the shift helper's, all of them).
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
	move.l	d6,px_cs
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
	move.w	d0,px_bp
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
	mulu.w	#$54,d2
	move.w	d2,px_bx		; BX = [BP+8] * 54h (16 bits)
	move.w	d2,d3
	add.w	#$980f,d3
	bsr	px_objbyte
	bne	px_decline
	move.b	d7,px_class		; [BX+980Fh]
	addq.w	#1,d3
	bsr	px_objbyte
	bne	px_decline
	move.b	d7,px_type		; [BX+9810h]
	moveq	#0,d2
	move.b	d7,d2
	mulu.w	#$12,d2
	move.w	d2,px_di		; DI = 12h * the type
	moveq	#0,d3
	move.w	($7ffe-$65be,a3),d3	; ES = [65BE]
	move.w	d3,px_es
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
.t2:	; the table word ES:[DI+469h], read now (no write before the original's read
	; can change it: checked above)
	move.l	a6,a1
	suba.l	d3,a1			; guest byte L at TOP - L
	move.b	(a1),d6			; low byte at L
	move.b	-1(a1),d7		; high byte at L + 1
	lsl.w	#8,d7
	move.b	d6,d7
	move.w	d7,px_size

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
	move.l	px_cs,d7
	move.w	#RET_EST1,d6
	bsr	px_estwords
	bsr	px_dist			; d6 the estimate, d7 the quarter it added second
	LST	$10,d6			; [BP-10h]
	move.w	d6,($7ffe-$d5e6,a3)
	swap	d6
	move.w	d6,($7ffe-$d5e8,a3)
	swap	d6
	move.l	d6,px_r
	move.l	d7,px_q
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
	move.w	px_bx,d7
	move.w	d7,($1a,a0)		; [BP-1Ah] = BX
	moveq	#0,d1
	move.w	px_size,d1		; the size, zero-extended
	cmpi.b	#$10,px_type
	beq.s	.shl
	cmpi.b	#$0d,px_type
	beq.s	.shl
	cmpi.b	#6,px_class
	beq.s	.sar
	cmpi.b	#5,px_class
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
	move.l	px_cs,d7
	move.w	#RET_EST2,d6
	bsr	px_estwords
	bsr	px_dist
	move.l	d6,px_r2
	; CMP DX,[BP-0Eh]; JA contact; JB none; CMP AX,[BP-10h]; JAE contact; else none
	move.l	px_r,d4
	move.l	d6,d5
	swap	d4
	swap	d5
	cmp.w	d4,d5
	bne.s	.cmp
	swap	d4
	swap	d5
.cmp:	move.w	d5,d7
	move.w	d4,d6
	bsr	px_cmpf
	cmp.w	d4,d5
	scc	px_hit			; not below: contact (the high words differ: above)
	; the registers: AX DX the estimate, CX BX its quarter, SI [BP+8], DI, ES
	movem.l	(sp)+,d0-d5/a1/a4/a5
	move.l	px_r2,d6
	move.w	d6,d0			; AX
	swap	d6
	move.w	d6,d2			; DX
	move.l	px_q2,d6
	move.w	d6,d1			; CX
	swap	d6
	move.w	d6,d3			; BX
	move.w	(-8,a0),d7
	movea.w	d7,a4			; SI = [BP+8]
	move.w	px_di,d7
	movea.w	d7,a5			; DI
	moveq	#0,d7
	move.w	px_es,d7
	move.w	d7,G_ES(a6)
	lsl.l	#4,d7
	lea	-$7fff(a6),a1
	suba.l	d7,a1
	tst.b	px_hit
	bne.s	.hit
	moveq	#PX_MISS,d7
	rts
.hit:	moveq	#PX_HIT,d7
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
	movem.l	(sp)+,d0-d5/a1/a4/a5
	move.l	px_r,d6
	move.w	d6,d0
	swap	d6
	move.w	d6,d2
	move.l	px_q,d6
	move.w	d6,d1
	swap	d6
	move.w	d6,d3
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
; c high, c low, b high, b low, a high, a low (a, b, c in d1, d2, d3), CS (d7.w),
; its return IP (d6.w), BP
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
	move.w	d7,($2c,a0)
	move.w	d6,($2e,a0)
	move.w	px_bp,($30,a0)
	rts

; px_dist: +08988 of a, b, c (d1, d2, d3, unsigned): d6 the estimate, d7 the quarter
; its CX:BX hold (BX the high word), also in px_q2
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
	move.l	d7,px_q2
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
	move.l	d7,px_q2
	rts
.c:	move.l	d2,d6			; else: b/4 + a/4 + c
	lsr.l	#2,d6
	move.l	d1,d7
	lsr.l	#2,d7
	add.l	d7,d6
	add.l	d3,d6
	move.l	d7,px_q2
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

	section	.bss,bss
	even
px_cs:		ds.l	1
px_r:		ds.l	1
px_q:		ds.l	1
px_q2:		ds.l	1
px_r2:		ds.l	1
px_bp:		ds.w	1
px_bx:		ds.w	1
px_di:		ds.w	1
px_es:		ds.w	1
px_size:	ds.w	1
px_type:	ds.b	1
px_class:	ds.b	1
px_hit:		ds.b	1
