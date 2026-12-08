; Native compute row (annotations/hle.csv kind compute, resume continue; Secret
; Weapons of the Luftwaffe's docs/native-compute.md contract, tools/compute_oracle.py),
; on the generated state-block equates. Owner decision 2026-11-25 (docs/design.md,
; "P8 hand natives"): FLIGHT's edge projection.
;
; rt_hle_edge_project: FLIGHT.OVL+21E61, the routine its caller calls at +21E19 (the
; CALL and the RETs stay generated), to the endpoints before its returns: +21EB5
; (MOV AX,1: every edge done), +21ED5 and +21EF8 (XOR AX,AX: a counter at 2F0Fh or
; 2F11h reached 0), and the exits +21F0F and +21FC9 (an edge's first or second
; vertex not projected yet that this native leaves to the generated code: see below).
;
; The routine: the edge list at [2B0D] (LES SI), [2AE9] edges of two bytes (the
; vertex, the edge), the next edge's vertex after each. Per edge e its class byte
; [354Ch + e] either ends the edge (80h), or flips its signs and swaps its two
; projected-vertex pointers (304Ch, 314Ch) with one of the counters at 2F0Eh..2F11h,
; or (0) computes it: each vertex's projection is cached by vertex (28C6h); a vertex
; without one gets an 8-byte record at [2AF3] (advanced by 8) holding its x and y
; projected through +2185C and +218F3 (each a divide by z through +2867B, rounded,
; clamped, recentred). Then the edge's z and x spans (3FDCh, 35ECh, with their signs
; at 2FCCh and 2F4Ch) and its clip class bits.
;
; Here: 68k code with the registers, flags and memory the original leaves at each
; endpoint, the calls' return addresses written below SP as their CALLs write them.
; The records are read and written through host pointers, their dwords as native
; longs (a vertex's x, y and z read before any store, which the record check allows;
; an edge's spans one subtraction each, its two records in a0 and a1, ES's base kept
; aside until the exit); the projections on longs, the divide inline. The projections are computed for z below
; 10000h and |x|, |y| below 1000000h (the divide's short paths); any other vertex not
; projected yet (z negative: the clipper +21B8D; z or |x| or |y| larger: the
; divide's long paths, which push), or one whose record the stores before its y read
; could change, leaves at the exit before the record is read (+21F0F, +21FC9).
;
; Declined (d7 = 0) before any guard call or write: TF set; DS above 9000h or below
; CS + 1000h (no store meets code or the screen); the list's segment below D001h
; (only the EMS frame's lists: the frame meets no store); the list past FFFFh; the
; records' room at [2AF3] (16 bytes an edge) past FFFFh; that room or the calls' words
; below SP meeting the vertex table (26C2h..28C5h), [2ADB], [2AE9] or [2AF3] (the
; reads the exits' check makes early, the edge count, the record pointer).
;
; ABI (docs/native-compute.md): d0-d3 AX CX DX BX, d4/d5 SP/BP xor 7FFFh,
; a4/a5 SI/DI, a1/a2/a3 ES/SS/DS bases, a6 TOP (guest byte L at TOP - L);
; d6.l = CS at entry; d6, d7, a0 scratch.

	include	"equates.i"

	xdef	rt_hle_edge_project
	xref	rt_ems_es

EP_DONE		equ	1		; +21EB5: MOV AX,1
EP_ZERO		equ	2		; +21ED5: XOR AX,AX
EP_ZERO2	equ	3		; +21EF8: XOR AX,AX
EP_V0		equ	4		; +21F0F: the first vertex left to the generated code
EP_V1		equ	5		; +21FC9: the second

; The return words the projections' CALLs leave below SP. The x projection's
; (+21F7B or +22035, then +21883 for its divide) are overwritten in the same
; slots by the y projection's, which always follows before any endpoint: only
; the y projection writes them.
RET_PY0		equ	$6772		; +21FA2: after the first vertex's y projection
RET_PY1		equ	$682d		; +2205D: the second vertex's
RET_DY		equ	$60ea		; +2191A: the y projection's divide

; Guest dwords are native longs: the one at DS offset o + k, for a record at o with
; host pointer p = a3 + 7FFEh - o, at (-2-k,p); its words at (-k,p).

; EP_DIV: +2867B for CX 0 (z below 10000h) on d6.l (the numerator, |x| shifted
; left 8) and d3.w (BX, z): d6.l rounded, unchanged for BX 0 or 1, else the
; quotient plus 1 when the remainder is above BX / 2. Uses d1 (CX, 0 throughout
; the original's divide and dead after it: the y projection sets it) and d7.
EP_DIV	macro
	cmp.w	#1,d3
	bls.s	.dr\@
	move.l	d6,d7
	swap	d7
	cmp.w	d3,d7
	bcc.s	.dl\@
	divu.w	d3,d6			; DIV BX: the quotient below 10000h
	move.l	d6,d7
	swap	d7			; the remainder
	and.l	#$ffff,d6
	bra.s	.do\@
.dl\@:	moveq	#0,d1
	move.w	d3,d1
	divul.l	d1,d7:d6		; two DIVs: the 32-bit quotient, the remainder
.do\@:	move.w	d3,d1
	lsr.w	#1,d1
	cmp.w	d1,d7
	bls.s	.dr\@
	addq.l	#1,d6
.dr\@:
	endm

; EP_SCALE: the projections' common part on d6.l (x or y), d3.w (z): its sign
; byte at DS:\1 (1 or FFh), |d6| << 8 divided, clamped to DX 7FFFh (unsigned:
; each projection applies the sign where it does). Uses d1 d7.
EP_SCALE	macro
	move.b	#1,($7fff-\1,a3)
	tst.l	d6
	bpl.s	.sp\@
	st	($7fff-\1,a3)
	neg.l	d6
.sp\@:	lsl.l	#8,d6
	EP_DIV
	tst.l	d6
	bpl.s	.sc\@
	swap	d6
	move.w	#$7fff,d6		; DX 7FFFh, AX kept
	swap	d6
.sc\@:
	endm

; EP_PROJX: +2185C on d6.l (x), d3.w (z): d6.l recentred by [4F21]. Its return
; words: EP_PROJY's (above).
EP_PROJX	macro
	EP_SCALE	$2f08
	tst.b	($7fff-$2f08,a3)
	bpl.s	.xs\@
	neg.l	d6
.xs\@:	moveq	#0,d7
	move.w	($7ffe-$4f21,a3),d7
	add.l	d7,d6
	endm

; EP_PROJY: +218F3 on d6.l (y), d3.w (z), \1 its CALL's return word: (r * E8BAh +
; 8000h) >> 16, the sign, [4F2D] and the dword [2F04]. BX E8BAh, CX the low
; product's carry word.
EP_PROJY	macro
	move.w	d4,d7
	addq.w	#2,d7
	move.w	#\1,(-1,a2,d7.w)	; CALL 218F3
	addq.w	#2,d7
	move.w	#RET_DY,(-1,a2,d7.w)	; CALL 2867B
	EP_SCALE	$2f0a
	move.w	#$e8ba,d3		; BX
	moveq	#0,d7
	move.w	d6,d7
	mulu.w	d3,d7			; the low word's product
	add.l	#$8000,d7
	swap	d7
	moveq	#0,d1
	move.w	d7,d1			; CX: its carry word
	swap	d6
	mulu.w	d3,d6			; the high word's product
	add.l	d1,d6
	tst.b	($7fff-$2f0a,a3)
	bpl.s	.ys\@
	neg.l	d6
.ys\@:	moveq	#0,d7
	move.w	($7ffe-$4f2d,a3),d7
	add.l	d7,d6
	add.l	($7ffc-$2f04,a3),d6
	endm

; EP_CHECK: d6 the vertex * 2. The record ([26C2+d6] + [2ADB]) projected here: z
; below 10000h, |x| and |y| below 1000000h, no wrap, and [rec+4, rec+12) meeting
; none of the stores before its y read (28C6h..2F08h, the records' room, the calls'
; words: each [lo, hi) met when lo - 12 < rec < hi - 4, the room's and the words'
; limits as DS offsets from the entry). Else to \1. Passed: d7.l the record's offset,
; a0 its host pointer. Uses d6 d7 a0.
EP_CHECK	macro
	lea	($7ffe-$26c2,a3),a0
	suba.l	d6,a0
	moveq	#0,d7
	move.w	(a0),d7
	add.w	($7ffe-$2adb,a3),d7	; the record
	cmp.w	#$fff0,d7
	bhi	\1
	cmp.l	#$28c6-12,d7
	bls.s	.ca\@
	cmp.l	#$2f09-4,d7
	bcs	\1
.ca\@:	cmp.l	ep_rlo,d7
	ble.s	.cb\@
	cmp.l	ep_rhi,d7
	blt	\1
.cb\@:	cmp.l	ep_klo,d7
	ble.s	.cc\@
	cmp.l	ep_khi,d7
	blt	\1
.cc\@:	lea	$7ffe(a3),a0
	suba.l	d7,a0			; a0: the record
	tst.w	(-10,a0)		; z's high word
	bne	\1
	move.l	(-2,a0),d6		; x: -FFFFFFh to FFFFFFh
	add.l	#$ffffff,d6
	cmp.l	#$1ffffff,d6
	bcc	\1
	move.l	(-6,a0),d6		; y
	add.l	#$ffffff,d6
	cmp.l	#$1ffffff,d6
	bcc	\1
	endm

; EP_VERTEX: the vertex at \1(a4) (BP its * 2) projected into a new record at
; [2AF3]: \2 the y projection's return word, \3 the exit when it is not projected
; here. Its x, y and z read first (EP_CHECK: no store before the y read meets
; them). Leaves the original's AX DX (the y result), BX CX (EP_PROJY's), BP (the
; record), DI (the new record).
EP_VERTEX	macro
	move.l	d5,d6
	EP_CHECK	\3
	move.w	d7,d5			; BP: the record
	move.w	(-8,a0),d3		; BX: z
	move.l	(-6,a0),d0		; y
	move.l	(-2,a0),d6		; x
	EP_PROJX
	moveq	#0,d7
	move.w	($7ffe-$2af3,a3),d7
	movea.l	d7,a5			; DI = [2AF3]
	addq.w	#8,($7ffe-$2af3,a3)
	lea	$7ffe(a3),a0
	suba.l	d7,a0			; a0: DI's record
	move.l	d6,(-2,a0)		; [DI], [DI+2]
	moveq	#0,d7
	move.b	\1(a4),d7
	add.w	d7,d7
	move.w	#$7ffe-$28c6,d6
	sub.w	d7,d6
	move.w	a5,(0,a3,d6.w)		; [28C6 + vertex * 2]: its projection
	move.l	d0,d6
	EP_PROJY	\2
	move.l	d6,(-6,a0)		; [DI+4], [DI+6]
	move.w	d6,d0			; AX
	swap	d6
	move.w	d6,d2			; DX
	endm

	section	.text,code

rt_hle_edge_project:
	tst.b	G_TF(a6)
	bne	ep_no
	moveq	#0,d7
	move.w	G_DS(a6),d7
	cmp.w	#$9000,d7
	bhi	ep_no
	sub.l	d6,d7
	cmp.l	#$1000,d7
	blt	ep_no
	cmpi.w	#$d001,($7ffe-$2b0f,a3)	; the list's segment
	bcs	ep_no
	movem.l	d0-d3/d5,-(sp)
	moveq	#0,d0
	move.w	G_DS(a6),d0
	lsl.l	#4,d0			; d0: DS * 16
	moveq	#0,d1
	move.b	($7fff-$2ae9,a3),d1	; the edges (0: 256)
	bne.s	.n
	move.w	#256,d1
.n:	moveq	#0,d2
	move.w	($7ffe-$2b0d,a3),d2	; the list's offset
	move.l	d1,d3
	add.l	d3,d3
	addq.l	#2,d3			; its bytes
	add.l	d2,d3
	cmp.l	#$10000,d3
	bhi	ep_decline
	; the records' room: DS:[A, A + 16 n)
	moveq	#0,d3
	move.w	($7ffe-$2af3,a3),d3
	move.l	d1,d5
	lsl.l	#4,d5
	add.l	d3,d5
	cmp.l	#$10000,d5
	bhi	ep_decline
	add.l	d0,d3
	add.l	d0,d5
	move.l	d3,ep_alo
	move.l	d5,ep_ahi
	; the calls' words: SS:[SP - 4, SP)
	move.w	d4,d3
	eor.w	#$7fff,d3		; SP
	and.l	#$ffff,d3
	subq.l	#4,d3
	bcs	ep_decline
	moveq	#0,d5
	move.w	G_SS(a6),d5
	lsl.l	#4,d5
	add.l	d5,d3
	move.l	d3,ep_slo
	addq.l	#4,d3
	move.l	d3,ep_shi
	; neither meets 26C2h..28C5h, 2ADBh..2ADCh, 2AE9h, 2AF3h..2AF4h
	lea	ep_fixed,a0
.f:	move.l	(a0)+,d3
	beq.s	.go
	move.l	(a0)+,d5
	add.l	d0,d3
	add.l	d0,d5			; [d3, d5)
	cmp.l	ep_ahi,d3
	bcc.s	.f1
	cmp.l	ep_alo,d5
	bhi	ep_decline
.f1:	cmp.l	ep_shi,d3
	bcc.s	.f
	cmp.l	ep_slo,d5
	bhi	ep_decline
	bra.s	.f
.go:	; EP_CHECK's limits as DS offsets: [lo, hi) met by [rec+4, rec+12) when
	; lo - 12 < rec < hi - 4
	move.l	ep_alo,d3
	sub.l	d0,d3
	sub.l	#12,d3
	move.l	d3,ep_rlo
	move.l	ep_ahi,d3
	sub.l	d0,d3
	subq.l	#4,d3
	move.l	d3,ep_rhi
	move.l	ep_slo,d3
	sub.l	d0,d3
	sub.l	#12,d3
	move.l	d3,ep_klo
	move.l	ep_shi,d3
	sub.l	d0,d3
	subq.l	#4,d3
	move.l	d3,ep_khi
	; committed: LES SI,[2B0D]
	moveq	#0,d6
	move.w	($7ffe-$2b0f,a3),d6
	move.w	d6,G_ES(a6)
	lsl.l	#4,d6
	lea	-$7fff(a6),a1
	suba.l	d6,a1
	move.w	d2,ep_si0
	move.l	d2,d7
	move.l	d1,d6
	add.l	d6,d6
	addq.l	#2,d6
	jsr	rt_ems_es		; a1: the base for the list's bytes
	move.l	a1,ep_a1		; (a1 the records' second pointer until the exit)
	movem.l	(sp)+,d0-d3/d5
	eor.w	#$7fff,d5		; BP
	and.l	#$ffff,d5
	moveq	#0,d7
	move.w	a5,d7
	movea.l	d7,a5			; DI
	moveq	#0,d7
	move.w	ep_si0,d7
	lea	$7fff(a1),a4
	suba.l	d7,a4			; a4: ES:[SI]
	move.l	a4,ep_a40
	and.l	#$ffff,d0
	and.l	#$ffff,d1
	and.l	#$ffff,d2
	and.l	#$ffff,d3

; +21E65: the edge loop
ep_loop:
	moveq	#0,d3
	move.b	-1(a4),d3		; BX: the edge
	lea	($7fff-$354c,a3),a0
	suba.l	d3,a0
	move.b	(a0),d0			; AL: its class
	cmp.b	#$80,d0
	beq	ep_21ea8
	lsr.b	#1,d0
	bcs	ep_21ed8
	lsr.b	#1,d0
	bcs	ep_21eb9
	lsr.b	#1,d0
	bcs	ep_21edc
	lsr.b	#1,d0
	bcs.s	ep_21e86
	bra	ep_21efb

; NEG [2F4C+BX]; NEG [2FCC+BX]; SHL BX,1; the words at 304C+BX and 314C+BX swapped
; through AX
ep_swap:
	lea	($7fff-$2f4c,a3),a0
	suba.l	d3,a0
	neg.b	(a0)
	neg.b	(-$80,a0)
	add.w	d3,d3
	lea	($7ffe-$304c,a3),a0
	suba.l	d3,a0
	move.w	(a0),d6
	move.w	(-$100,a0),d0
	move.w	d6,(-$100,a0)
	move.w	d0,(a0)
	rts

ep_21e86:
	bsr.s	ep_swap
ep_21e9c:
	addq.b	#1,($7fff-$2f0e,a3)
	bra.s	ep_21eac
ep_21ea2:
	addq.b	#1,($7fff-$2f0f,a3)
	beq	ep_zero			; CF 0 (the OR before)
ep_21ea8:
	addq.b	#1,($7fff-$2f10,a3)
ep_21eac:
	subq.l	#2,a4			; ADD SI,2
	subq.b	#1,($7fff-$2ae9,a3)
	bne	ep_loop
	; +21EB5: DEC to 0, CF the ADD's
	bsr	ep_si
	clr.b	G_AF(a6)
	moveq	#4,d7			; ZF
	cmp.w	#2,d6
	bcc.s	.c
	moveq	#5,d7			; SI wrapped: CF
.c:	move.b	d7,G_FL+1(a6)
	clr.b	G_PF(a6)
	moveq	#EP_DONE,d7
	bra	ep_out

ep_21eb9:
	bsr	ep_swap
ep_21ecf:
	addq.b	#1,($7fff-$2f11,a3)
	bne.s	ep_21eac
	bra	ep_zero			; CF 0 (the SHL or the OR)

ep_21ed8:
	addq.b	#1,($7fff-$2f10,a3)
ep_21edc:
	bsr	ep_swap
ep_21ef2:
	addq.b	#1,($7fff-$2f0f,a3)
	bne.s	ep_21eac
	move.b	#$10,G_AF(a6)		; INC to 0: AF; CF 0 (the SHL or the OR)
	move.b	#4,G_FL+1(a6)
	clr.b	G_PF(a6)
	moveq	#EP_ZERO2,d7
	bra	ep_out

ep_zero:
	move.b	#$10,G_AF(a6)
	move.b	#4,G_FL+1(a6)
	clr.b	G_PF(a6)
	moveq	#EP_ZERO,d7
	bra	ep_out

; d6 = SI now
ep_si:
	move.l	ep_a40,d6
	sub.l	a4,d6
	add.w	ep_si0,d6
	rts

; +21EFB: an edge computed
ep_21efb:
	moveq	#0,d5
	move.b	(a4),d5
	add.w	d5,d5			; BP: the first vertex * 2
	lea	($7ffe-$28c6,a3),a0
	suba.l	d5,a0
	moveq	#0,d7
	move.w	(a0),d7
	movea.l	d7,a5			; DI: its projection
	bne	ep_21fa8
	EP_VERTEX	0,RET_PY0,ep_exit_v0

; +21FA8
ep_21fa8:
	moveq	#0,d3
	move.b	-1(a4),d3
	add.w	d3,d3			; BX: the edge * 2
	lea	($7ffe-$304c,a3),a0
	suba.l	d3,a0
	move.w	a5,(a0)			; [304C+BX] = DI
	moveq	#0,d5
	move.b	-2(a4),d5
	add.w	d5,d5			; BP: the second vertex * 2
	lea	($7ffe-$28c6,a3),a0
	suba.l	d5,a0
	moveq	#0,d7
	move.w	(a0),d7
	movea.l	d7,a5
	bne	ep_22063
	EP_VERTEX	-2,RET_PY1,ep_exit_v1

; +22063: the edge's spans, a0 and a1 the two records (DI's and BP's), the
; table entries indexed from a3 by brief index words (7FFFh - table - edge)
ep_22063:
	moveq	#0,d3
	move.b	-1(a4),d3		; BX: the edge
	lea	($7fff-$354c,a3),a0
	suba.l	d3,a0
	clr.b	(a0)			; [354C+BX] = BH
	add.w	d3,d3
	lea	($7ffe-$314c,a3),a0
	suba.l	d3,a0
	move.w	a5,(a0)			; [314C+BX] = DI
	moveq	#0,d5
	move.w	($100,a0),d5		; BP = [304C+BX]
	lsr.w	#1,d3
	move.l	a5,d6
	lea	$7ffe(a3),a0
	suba.l	d6,a0			; a0: DI's record
	lea	$7ffe(a3),a1
	suba.l	d5,a1			; a1: BP's
	move.w	#$7fff-$2fcc,d7
	sub.w	d3,d7
	move.b	#1,(0,a3,d7.w)		; [2FCC+BX] = 1
	move.l	(-6,a0),d2		; DX:AX = [DI+4]
	sub.l	(-6,a1),d2		; SUB AX; SBB DX: - [BP+4]
	bge.s	.z
	neg.b	(0,a3,d7.w)
	neg.l	d2
.z:	move.w	d2,d0			; AX
	move.w	d3,d7
	lsl.w	#2,d7
	neg.w	d7
	add.w	#$7ffc-$3fdc,d7
	move.l	d2,(0,a3,d7.w)		; [3FDC+4BX], [3FDE+4BX]
	swap	d2			; DX
	move.w	d2,d1			; CX = DX
	move.w	#$7fff-$2f4c,d7
	sub.w	d3,d7
	move.b	#1,(0,a3,d7.w)		; [2F4C+BX] = 1
	move.l	(-2,a0),d2		; DX:AX = [DI]
	sub.l	(-2,a1),d2		; - [BP]
	bge.s	.x
	neg.b	(0,a3,d7.w)
	neg.l	d2
.x:	move.w	d2,d0
	move.w	d3,d7
	lsl.w	#2,d7
	neg.w	d7
	add.w	#$7ffc-$35ec,d7
	move.l	d2,(0,a3,d7.w)		; [35EC+4BX], [35EE+4BX]
	swap	d2
	move.w	#$7fff-$2fcc,d7		; +220D4
	sub.w	d3,d7
	tst.b	(0,a3,d7.w)
	bmi.s	ep_2211e
	move.w	d3,d7
	lsl.w	#2,d7
	neg.w	d7
	add.w	#$7ffc-$3fdc,d7
	tst.l	(0,a3,d7.w)		; the z span 0
	beq.s	ep_22110
	tst.w	(-6,a0)			; +220F5: [DI+6]
	bmi.s	ep_22110
	tst.w	(-6,a1)			; [BP+6]
	bmi.s	ep_22137
	bne.s	ep_22110
	move.w	($7ffe-$4f29,a3),d3	; BX = [4F29]
	move.w	(-4,a1),d6		; [BP+4]
	cmp.w	d3,d6
	bcc.s	ep_22110
	bra.s	ep_22137

ep_2211e:
	tst.w	(-6,a1)			; [BP+6]
	bmi.s	ep_22110
	tst.w	(-6,a0)			; [DI+6]
	bmi.s	ep_22137
	bne.s	ep_22110
	move.w	($7ffe-$4f29,a3),d3
	move.w	(-4,a0),d6		; [DI+4]
	cmp.w	d3,d6
	bcs.s	ep_22137
ep_22110:
	moveq	#0,d3
	move.b	-1(a4),d3
	lea	($7fff-$354c,a3),a0
	suba.l	d3,a0
	ori.b	#4,(a0)
	bra	ep_21ef2

ep_22137:
	moveq	#0,d3
	move.b	-1(a4),d3		; BX: the edge
	move.w	#$7fff-$2f4c,d7
	sub.w	d3,d7
	tst.b	(0,a3,d7.w)
	bmi.s	ep_2216d
	tst.w	(-2,a0)			; [DI+2]
	bmi.s	ep_22196
	bne.s	ep_22153
	tst.w	(a0)			; [DI]
	beq.s	ep_22196
ep_22153:
	tst.w	(-2,a1)			; [BP+2]
	bmi.s	ep_2218e
	bne.s	ep_22165
	move.w	(a1),d5			; BP = [BP]
	cmp.w	($7ffe-$4f1d,a3),d5
	bcs.s	ep_2218e
ep_22165:
	lea	($7fff-$354c,a3),a0
	suba.l	d3,a0
	ori.b	#1,(a0)
	bra	ep_21ea2

ep_2216d:
	tst.w	(-2,a1)			; [BP+2]
	bmi.s	ep_22196
	bne.s	ep_2217d
	tst.w	(a1)			; [BP]
	beq.s	ep_22196
ep_2217d:
	tst.w	(-2,a0)			; [DI+2]
	bmi.s	ep_2218e
	bne.s	ep_22165
	move.w	(a0),d5			; BP = [DI]
	cmp.w	($7ffe-$4f1d,a3),d5
	bcc.s	ep_22165
ep_2218e:
	lea	($7fff-$354c,a3),a0
	suba.l	d3,a0
	ori.b	#8,(a0)
	bra	ep_21e9c

ep_22196:
	lea	($7fff-$354c,a3),a0
	suba.l	d3,a0
	ori.b	#2,(a0)
	bra	ep_21ecf

; the exits: BP the vertex * 2, DI 0, the flags of OR DI,DI
ep_exit_v0:
	moveq	#EP_V0,d7
	bra.s	ep_exit
ep_exit_v1:
	moveq	#EP_V1,d7
ep_exit:
	clr.b	G_AF(a6)
	move.b	#4,G_FL+1(a6)
	clr.b	G_PF(a6)

; d7 the resume: the guest registers back in their ABI form
ep_out:
	movea.l	ep_a1,a1		; ES's base
	bsr	ep_si
	movea.w	d6,a4			; SI
	move.w	a5,d6
	movea.w	d6,a5			; DI
	eor.w	#$7fff,d5		; BP
	and.l	#$ffff,d0
	and.l	#$ffff,d1
	and.l	#$ffff,d2
	and.l	#$ffff,d3
	rts

ep_decline:
	movem.l	(sp)+,d0-d3/d5
ep_no:	moveq	#0,d7
	rts

	section	.data,data
; the fixed reads and stores the records' room and the calls' words must not meet:
; DS offsets [lo, hi)
ep_fixed:
	dc.l	$26c2,$28c6,$2adb,$2add,$2ae9,$2aea,$2af3,$2af5,0

	section	.bss,bss
ep_rlo:		ds.l	1
ep_rhi:		ds.l	1
ep_klo:		ds.l	1
ep_khi:		ds.l	1
ep_a1:		ds.l	1
ep_alo:		ds.l	1
ep_ahi:		ds.l	1
ep_slo:		ds.l	1
ep_shi:		ds.l	1
ep_a40:		ds.l	1
ep_si0:		ds.w	1
